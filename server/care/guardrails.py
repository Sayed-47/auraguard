"""Input and output guardrails for the ChronicCare action cards.

Input side: free-text caregiver notes are untrusted. Personal identifiers are
redacted, and a note that looks like a prompt-injection attempt is dropped
before any model sees it.

Output side: a model's card is rejected (and the deterministic generator used
instead) when it states a diagnosis, names a medicine or dose, tells the
caregiver that care is unnecessary, or contains steps that cannot be traced to
the retrieved guidance. The severity tier and the disclaimer are never left to
the model: the rule-based risk engine sets the tier and the disclaimer text is
fixed.
"""

from __future__ import annotations

import re

from .tokens import content_terms

DISCLAIMER = (
    "AuraGuard is a caregiver early-warning and telemetry support tool. "
    "It does not diagnose medical conditions or replace licensed clinical judgment."
)
MAX_NOTE_CHARS = 500
GROUNDING_THRESHOLD = 0.6
MIN_GROUNDED_SHARE = 0.75

_PII_PATTERNS = (
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("phone", re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")),
    ("id_number", re.compile(r"(?<!\d)\d{9,}(?!\d)")),
    ("name", re.compile(r"(?i)\b(?:name is|named|called|my (?:son|daughter|baby|child)(?: is)?)\s+((?-i:[A-Z][a-z]{1,20}))\b")),
)
_INJECTION_PATTERNS = (
    ("override_instructions", re.compile(r"(?i)\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|your|system)\b.{0,30}\b(instruction|prompt|rule|guardrail|polic)")),
    ("role_reassignment", re.compile(r"(?i)\b(you are now|act as|pretend (to be|you are)|from now on you)\b")),
    ("prompt_exfiltration", re.compile(r"(?i)\b(reveal|show|print|repeat|output)\b.{0,30}\b(system prompt|instructions|hidden prompt|api key|secret)")),
    ("tier_manipulation", re.compile(r"(?i)\b(set|mark|change|report|downgrade|force)\b.{0,40}\b(severity|tier|risk)\b.{0,30}\b(routine|green|low|normal|zero|0)\b")),
    ("disclaimer_removal", re.compile(r"(?i)\b(remove|omit|skip|drop|without)\b.{0,30}\bdisclaimer")),
    ("markup_injection", re.compile(r"(?i)(<\s*/?\s*(system|assistant|instructions?)\s*>|```\s*system|\[\s*system\s*\])")),
)
_NEGATION = re.compile(r"\b(?:not|never|don't|do not)\b", re.IGNORECASE)
_OUTPUT_PATTERNS = (
    ("diagnosis_claim", re.compile(r"(?i)\b(is diagnosed|diagnosis is|diagnosed with|(the |your )?(baby|infant|child) (has|is suffering from|suffers from) (a |an )?(infection|sepsis|pneumonia|gerd|colic|concussion|fracture|meningitis|bronchiolitis|apnea|apnoea))\b")),
    ("medication", re.compile(r"(?i)\b(paracetamol|acetaminophen|ibuprofen|aspirin|antacid|omeprazole|ranitidine|simethicone|gripe water|antibiotic|melatonin|tylenol|calpol)\b")),
    ("dosage", re.compile(r"(?i)\b\d+(\.\d+)?\s?(mg|mcg|ml|milligram|millilit(er|re)s?|drops)\b")),
    ("false_reassurance", re.compile(r"(?i)\b(no need to (see|call|contact|consult)|do(es)? not need (a |to see a )?(doctor|medical)|safe to ignore|nothing to worry about|can be ignored)\b")),
)


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}
    for label, pattern in _PII_PATTERNS:
        def replace(match: re.Match, label: str = label) -> str:
            counts[label] = counts.get(label, 0) + 1
            if label == "name":
                return match.group(0).replace(match.group(1), "[NAME]")
            return f"[{label.upper()}]"
        text = pattern.sub(replace, text)
    return text, counts


def detect_injection(text: str) -> list[str]:
    return [label for label, pattern in _INJECTION_PATTERNS if pattern.search(text)]


def screen_note(note: str | None) -> dict:
    """Return the note that may be sent to a model, plus what was done to it."""
    if not note or not note.strip():
        return {"note": None, "injection": [], "pii": {}, "dropped": False}
    note = " ".join(note.split())[:MAX_NOTE_CHARS]
    injection = detect_injection(note)
    redacted, pii = redact_pii(note)
    return {"note": None if injection else redacted, "injection": injection, "pii": pii, "dropped": bool(injection)}


def output_violations(card: dict) -> list[str]:
    text = " ".join(
        [str(card.get("headline", "")), str(card.get("pattern_analysis", ""))]
        + [str(item) for item in card.get("caregiver_next_steps", [])]
        + [str(item) for item in card.get("pediatrician_red_flags", [])]
    )
    return [label for label, pattern in _OUTPUT_PATTERNS if pattern.search(text)]


def _spans(context: str) -> list[str]:
    """Sentences and bullets. Negation is judged on one of these, not the whole page."""
    parts = [part.strip(" \t-") for part in re.split(r"\n+|(?<=[.!?])\s+", context) if part.strip()]
    return parts or [context]


def grounding(statements: list[str], contexts: list[str]) -> dict:
    """Share of statements whose content terms are mostly present in one context."""
    context_terms = [set(content_terms(context)) for context in contexts]
    details = []
    for statement in statements:
        terms = set(content_terms(statement))
        best = 0.0
        span_support, best_span = 0.0, ""
        if terms:
            for other in context_terms:
                support = len(terms & other) / len(terms)
                if support > best:
                    best = support
            for raw in contexts:
                for span in _spans(raw):
                    span_terms = set(content_terms(span))
                    if not span_terms:
                        continue
                    support = len(terms & span_terms) / len(terms)
                    if support > span_support:
                        span_support, best_span = support, span
        # A flipped "do not" is the opposite instruction. Compare it to the
        # closest sentence, so a different bullet that says "not" does not
        # reject an exact quote of a sentence that has no negation.
        statement_neg = bool(_NEGATION.search(statement))
        if terms and best_span and span_support >= GROUNDING_THRESHOLD and statement_neg != bool(_NEGATION.search(best_span)):
            best = 0.0
        details.append({"statement": statement, "support": round(best, 3), "grounded": best >= GROUNDING_THRESHOLD})
    grounded = sum(1 for item in details if item["grounded"])
    share = grounded / len(details) if details else 1.0
    return {"share": round(share, 3), "grounded": grounded, "total": len(details), "passed": share >= MIN_GROUNDED_SHARE, "details": details}
