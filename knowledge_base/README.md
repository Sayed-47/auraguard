# AuraGuard caregiver knowledge base

Short, conservative caregiver guidance used as the retrieval corpus for the
ChronicCare action cards (`server/care/`). Every action-card step must be
traceable to a bullet in one of these files.

**Status and limits**

- These are the team's plain-language paraphrases of widely published public
  guidance (WHO newborn danger signs and home-care counselling; American
  Academy of Pediatrics safe-sleep and fever guidance). They are **not**
  verbatim copies and have **not been reviewed by a clinician**.
- They exist to demonstrate grounded retrieval. Before any real-world use the
  corpus must be replaced or signed off by a licensed paediatric professional.
- AuraGuard is a caregiver early-warning and telemetry support tool. It does
  not diagnose medical conditions or replace licensed clinical judgment.

File format: each file has `## Caregiver steps` and `## Seek medical care if`
sections whose bullets are the only text the deterministic card generator may
quote. Each bullet is cited as a stable id (`SS-01` for the first step in
`safe_sleep.md`, and the same pattern for the other files). The id is a
label for review. It is not a clinician's signature, and `reviewed_by` is
still empty.
