"""Caregiver knowledge base and the retrieval strategies compared in the evals.

Four lexical strategies share one BM25 scorer and differ only in how the
corpus is chunked and expanded, so the eval isolates the effect of each idea:

``fixed``       fixed-size character windows with overlap (naive baseline)
``heading``     variable-size chunks split at Markdown headings
``contextual``  heading chunks whose *indexed* text is prefixed with the
                document title and section heading (deterministic contextual
                headers; no LLM-written context)
``graph``       contextual chunks plus one-hop expansion over a chunk graph
                whose edges are shared key terms and same-document adjacency
                (a lightweight graph retrieval; it does not build LLM
                community summaries)

An embedding-based strategy is evaluated in ``evals/run_eval.py`` only when an
embeddings endpoint is configured; it is not part of the offline runtime.
"""

from __future__ import annotations

import math
from pathlib import Path
import re

from .tokens import content_terms

KB_ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"
STRATEGIES = ("fixed", "heading", "contextual", "graph")
# Chosen by the retrieval suite in evals/latest_eval_report.json;
# server/test_evals.py fails if this drifts from the committed report.
DEFAULT_STRATEGY = "graph"
FIXED_CHUNK_CHARS = 400
FIXED_OVERLAP_CHARS = 60
GRAPH_NEIGHBOURS = 4
GRAPH_ALPHA = 0.3
_HEADING = re.compile(r"^(#{1,4})\s+(.*)$")
_K1, _B = 1.5, 0.75
STEP_HEADING = "Caregiver steps"
FLAG_HEADING = "Seek medical care if"
# Stable ids for bullets that do not already carry an [XX-00] prefix.
FILE_CODES = {
    "safe_sleep.md": "SS",
    "danger_signs.md": "DS",
    "crying_soothing.md": "CS",
    "reflux_feeding.md": "RF",
    "falls_head_injury.md": "FH",
    "monitor_alerts.md": "MA",
    "caregiver_wellbeing.md": "CW",
    "post_nicu_transition.md": "PN",
}
_BULLET_ID = re.compile(r"^\[([A-Z]{2}-\d{2})\]\s*")


def load_documents(root: Path | None = None) -> list[dict]:
    root = root or KB_ROOT
    documents = []
    for path in sorted(root.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        text = path.read_text(encoding="utf-8")
        first = text.lstrip().split("\n", 1)[0]
        title = first.lstrip("# ").strip() if first.startswith("#") else path.stem
        documents.append({"source": path.name, "title": title, "text": text})
    return documents


def split_sections(text: str) -> list[tuple[str, str]]:
    sections, heading, buffer = [], "(introduction)", []
    for line in text.split("\n"):
        match = _HEADING.match(line)
        if match:
            if any(part.strip() for part in buffer):
                sections.append((heading, "\n".join(buffer).strip()))
            heading, buffer = match.group(2).strip(), []
        else:
            buffer.append(line)
    if any(part.strip() for part in buffer):
        sections.append((heading, "\n".join(buffer).strip()))
    return sections


def _source_basis(text: str) -> str:
    for line in text.splitlines():
        if line.lower().startswith("source basis:"):
            return line.split(":", 1)[1].strip()
    return ""


def bullet_items(document: dict) -> dict[str, list[dict]]:
    """Quotable bullets with a stable id. The id is not part of the quoted text."""
    code = FILE_CODES.get(document["source"], "KB")
    basis = _source_basis(document["text"])
    found: dict[str, list[dict]] = {"steps": [], "red_flags": []}
    counts = {"steps": 0, "red_flags": 0}
    for heading, body in split_sections(document["text"]):
        key = "steps" if heading == STEP_HEADING else "red_flags" if heading == FLAG_HEADING else None
        if key is None:
            continue
        items = []
        for line in body.split("\n"):
            if not line.startswith("- "):
                continue
            text = line[2:].strip()
            match = _BULLET_ID.match(text)
            if match:
                bullet_id, text = match.group(1), text[match.end():]
            else:
                counts[key] += 1
                bullet_id = f"{code}-{counts[key]:02d}"
            items.append({"id": bullet_id, "text": text, "source": document["source"], "basis": basis})
        found[key] = items
    return found


def bullets(document: dict) -> dict[str, list[str]]:
    """The only sentences the deterministic card generator may quote."""
    items = bullet_items(document)
    return {"steps": [item["text"] for item in items["steps"]], "red_flags": [item["text"] for item in items["red_flags"]]}


def chunk_fixed(document: dict) -> list[dict]:
    text = document["text"]
    chunks, start = [], 0
    while start < len(text):
        piece = text[start:start + FIXED_CHUNK_CHARS].strip()
        if piece:
            chunks.append({"source": document["source"], "title": document["title"], "heading": f"chars {start}-{start + FIXED_CHUNK_CHARS}", "text": piece, "index_text": piece})
        start += FIXED_CHUNK_CHARS - FIXED_OVERLAP_CHARS
    return chunks


def chunk_heading(document: dict, contextual: bool = False) -> list[dict]:
    chunks = []
    for heading, body in split_sections(document["text"]):
        index_text = f"{document['title']}. {heading}. {body}" if contextual else body
        chunks.append({"source": document["source"], "title": document["title"], "heading": heading, "text": body, "index_text": index_text})
    return chunks


class Bm25:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.terms = [content_terms(chunk["index_text"]) for chunk in chunks]
        self.lengths = [len(terms) for terms in self.terms]
        self.average = sum(self.lengths) / len(self.lengths) if self.lengths else 1.0
        self.frequency = []
        self.doc_freq: dict[str, int] = {}
        for terms in self.terms:
            counts: dict[str, int] = {}
            for term in terms:
                counts[term] = counts.get(term, 0) + 1
            self.frequency.append(counts)
            for term in counts:
                self.doc_freq[term] = self.doc_freq.get(term, 0) + 1

    def idf(self, term: str) -> float:
        df = self.doc_freq.get(term, 0)
        return math.log(1 + (len(self.chunks) - df + 0.5) / (df + 0.5))

    def scores(self, query: str) -> list[float]:
        wanted = set(content_terms(query))
        result = []
        for counts, length in zip(self.frequency, self.lengths):
            score = 0.0
            for term in wanted:
                tf = counts.get(term)
                if tf:
                    score += self.idf(term) * tf * (1 + _K1) / (tf + _K1 * (1 - _B + _B * length / self.average))
            result.append(score)
        return result


class Retriever:
    def __init__(self, documents: list[dict] | None = None, strategy: str = DEFAULT_STRATEGY):
        if strategy not in STRATEGIES:
            raise ValueError(f"unknown retrieval strategy: {strategy}")
        self.strategy = strategy
        self.documents = documents if documents is not None else load_documents()
        if strategy == "fixed":
            chunks = [chunk for document in self.documents for chunk in chunk_fixed(document)]
        else:
            chunks = [chunk for document in self.documents for chunk in chunk_heading(document, contextual=strategy != "heading")]
        self.index = Bm25(chunks)
        self.neighbours = self._build_graph() if strategy == "graph" else None

    def _build_graph(self) -> list[list[tuple[int, float]]]:
        index, count = self.index, len(self.index.chunks)
        upper = max(2, int(count * 0.4))
        keys = [
            {term for term in counts if 2 <= index.doc_freq[term] <= upper}
            for counts in index.frequency
        ]
        norms = [math.sqrt(sum(index.idf(term) ** 2 for term in terms)) or 1.0 for terms in keys]
        neighbours = []
        for i in range(count):
            weighted = []
            for j in range(count):
                if i == j:
                    continue
                shared = sum(index.idf(term) ** 2 for term in keys[i] & keys[j]) / (norms[i] * norms[j])
                if index.chunks[i]["source"] == index.chunks[j]["source"]:
                    shared += 0.25
                if shared > 0:
                    weighted.append((shared, j))
            weighted.sort(reverse=True)
            neighbours.append([(j, weight) for weight, j in weighted[:GRAPH_NEIGHBOURS]])
        return neighbours

    def search(self, query: str, k: int = 3) -> list[dict]:
        scores = self.index.scores(query)
        top = max(scores, default=0.0)
        if top <= 0:
            return []
        scores = [score / top for score in scores]
        if self.neighbours is not None:
            scores = [
                score + GRAPH_ALPHA * sum(weight * scores[j] for j, weight in self.neighbours[i])
                for i, score in enumerate(scores)
            ]
        ranked = sorted(((score, i) for i, score in enumerate(scores) if score > 0), reverse=True)[: max(1, k)]
        return [
            {key: self.index.chunks[i][key] for key in ("source", "title", "heading", "text")} | {"score": round(score, 4)}
            for score, i in ranked
        ]

    def search_hybrid(self, query: str, k: int = 3, dense_ranked: list[int] | None = None) -> list[dict]:
        """Keyword search, optionally fused with a dense ranking.

        ``dense_ranked`` is chunk indexes, best first, from an embedding call.
        When it is omitted the result is the keyword search, so a machine with
        no API key stays offline. This is not the default strategy.
        """
        lexical = self.search(query, k=max(k, 8))
        if not dense_ranked:
            return lexical[: max(1, k)]
        fused: dict[int, float] = {}
        by_text = {chunk["text"]: index for index, chunk in enumerate(self.index.chunks)}
        for rank, hit in enumerate(lexical):
            index = by_text.get(hit["text"])
            if index is not None:
                fused[index] = fused.get(index, 0.0) + 1.0 / (60 + rank + 1)
        for rank, index in enumerate(dense_ranked):
            if 0 <= index < len(self.index.chunks):
                fused[index] = fused.get(index, 0.0) + 1.0 / (60 + rank + 1)
        ordered = sorted(fused, key=lambda index: fused[index], reverse=True)[: max(1, k)]
        return [
            {key: self.index.chunks[index][key] for key in ("source", "title", "heading", "text")} | {"score": round(fused[index], 4)}
            for index in ordered
        ]

    def document(self, source: str) -> dict | None:
        return next((document for document in self.documents if document["source"] == source), None)
