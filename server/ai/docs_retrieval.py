"""Variable-size Markdown chunking + BM25 retrieval over the AuraGuard docs.

Pure standard library. Used by the MCP ``search_auraguard_docs`` tool so an
agent can answer setup/protocol questions from the project's own
documentation. Sections are split on ATX headings (natural, variable sizes);
oversized sections are sub-chunked at paragraph boundaries with a small
overlap so ranking units stay focused.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

MAX_CHUNK_CHARS = 1200
OVERLAP_CHARS = 150
_BM25_K1 = 1.5
_BM25_B = 0.75
_TOKEN = re.compile(r"[a-z0-9]+")
_HEADING = re.compile(r"^(#{1,4})\s+(.*)$")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def chunk_markdown(text: str, source: str) -> list[dict]:
    """Split Markdown into heading-anchored, variable-size chunks."""
    lines = text.split("\n")
    sections: list[dict] = []
    heading = "(introduction)"
    buffer: list[str] = []
    for line in lines:
        match = _HEADING.match(line)
        if match:
            if any(part.strip() for part in buffer):
                sections.append({"heading": heading, "body": "\n".join(buffer).strip()})
            heading = match.group(2).strip()
            buffer = [line]
        else:
            buffer.append(line)
    if any(part.strip() for part in buffer):
        sections.append({"heading": heading, "body": "\n".join(buffer).strip()})

    chunks: list[dict] = []
    for section in sections:
        body = section["body"]
        if len(body) <= MAX_CHUNK_CHARS:
            chunks.append({"source": source, "heading": section["heading"], "text": body})
            continue
        # sub-chunk long sections at paragraph boundaries with overlap
        paragraphs = [part for part in body.split("\n\n") if part.strip()]
        current = ""
        for paragraph in paragraphs:
            candidate = (current + "\n\n" + paragraph).strip() if current else paragraph
            if len(candidate) > MAX_CHUNK_CHARS and current:
                chunks.append({"source": source, "heading": section["heading"], "text": current})
                tail = current[-OVERLAP_CHARS:]
                current = (tail + "\n\n" + paragraph).strip()
            else:
                current = candidate
        if current:
            chunks.append({"source": source, "heading": section["heading"], "text": current})
    return chunks


class Bm25Index:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.tokens = [tokenize(chunk["text"]) for chunk in chunks]
        self.doc_len = [len(tokens) for tokens in self.tokens]
        self.avg_len = sum(self.doc_len) / len(self.doc_len) if self.doc_len else 1.0
        self.doc_freq: dict[str, int] = {}
        for tokens in self.tokens:
            for token in set(tokens):
                self.doc_freq[token] = self.doc_freq.get(token, 0) + 1

    def search(self, query: str, limit: int = 5) -> list[dict]:
        n_docs = len(self.chunks)
        if not n_docs:
            return []
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        scores = []
        for idx, tokens in enumerate(self.tokens):
            if not tokens:
                continue
            term_freq: dict[str, int] = {}
            for token in tokens:
                term_freq[token] = term_freq.get(token, 0) + 1
            score = 0.0
            for token in set(query_tokens):
                if token not in term_freq:
                    continue
                df = self.doc_freq.get(token, 0)
                idf = math.log(1 + (n_docs - df + 0.5) / (df + 0.5))
                tf = term_freq[token]
                norm = tf * (1 + _BM25_K1) / (tf + _BM25_K1 * (1 - _BM25_B + _BM25_B * self.doc_len[idx] / self.avg_len))
                score += idf * norm
            if score > 0:
                scores.append((score, idx))
        scores.sort(reverse=True)
        results = []
        for score, idx in scores[: max(1, limit)]:
            chunk = self.chunks[idx]
            snippet = " ".join(chunk["text"].split())[:400]
            results.append({
                "source": chunk["source"],
                "heading": chunk["heading"],
                "snippet": snippet,
                "score": round(score, 3),
            })
        return results


def load_corpus(root: Path) -> list[dict]:
    """Chunk the project's Markdown documentation."""
    files = [root / "README.md"]
    docs = root / "docs"
    if docs.is_dir():
        files.extend(sorted(docs.rglob("*.md")))
    firmware = root / "firmware" / "README.md"
    if firmware.is_file():
        files.append(firmware)
    chunks: list[dict] = []
    for path in files:
        if path.is_file():
            relative = path.relative_to(root).as_posix()
            chunks.extend(chunk_markdown(path.read_text(encoding="utf-8", errors="replace"), relative))
    return chunks
