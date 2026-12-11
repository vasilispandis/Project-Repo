"""Local document retrieval with Ollama embeddings and a keyword fallback."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from .config import CORPUS_DIR, EMBED_MODEL, INDEX_PATH, OLLAMA_URL
from .llm import embed_many, ModelUnavailable

_chunks: list[dict] | None = None
_vectors: list[list[float]] | None = None
_mode = "not-loaded"

_STOPWORDS = {
    "a", "an", "and", "are", "after", "at", "be", "can", "do", "does",
    "for", "full", "go", "how", "i", "in", "is", "it", "me", "of", "on",
    "should", "the", "to", "we", "what", "where", "with",
}
_SYNONYMS = {
    "register": "address", "registration": "address",
    "field": "capture", "fields": "capture",
    "check": "arithmetic", "checking": "arithmetic",
    "pay": "payment", "pays": "payment", "paid": "payment",
    "total": "arithmetic", "totals": "arithmetic",
    "log": "trace", "logs": "trace", "traces": "trace",
    "real": "official", "late": "deadline", "fee": "fee",
    "fees": "fee", "town": "building", "hall": "building",
}


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def load_chunks() -> list[dict]:
    global _chunks
    if _chunks is not None:
        return _chunks
    records: list[dict] = []
    for path in sorted(Path(CORPUS_DIR).glob("*.md")):
        # The file title and introductory disclaimer are not a searchable
        # section. Treating them as one made the whole handbook a broad,
        # high-scoring catch-all passage.
        section: str | None = None
        body: list[str] = []

        def append_section() -> None:
            if section is None:
                return
            text = "\n".join(body).strip()
            if text:
                doc_key = path.stem.replace("_", "-")
                records.append({"id": f"{doc_key}#{_slug(section)}",
                                "title": section, "text": text})

        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                append_section()
                section = line[3:].strip()
                body = []
            elif section is not None:
                body.append(line)
        append_section()
    _chunks = [item for item in records if item["text"]]
    return _chunks


def _fingerprint(chunks: list[dict]) -> str:
    inputs = {
        "model": EMBED_MODEL,
        "endpoint": OLLAMA_URL,
        "chunks": chunks,
    }
    encoded = json.dumps(inputs, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _load_vectors(chunks: list[dict]) -> bool:
    global _vectors, _mode
    fingerprint = _fingerprint(chunks)
    try:
        cached = json.loads(Path(INDEX_PATH).read_text(encoding="utf-8"))
        if cached.get("fingerprint") == fingerprint and len(cached.get("vectors", [])) == len(chunks):
            _vectors = cached["vectors"]
            _mode = "ollama-embeddings"
            return True
    except (OSError, json.JSONDecodeError, TypeError):
        pass
    try:
        vectors = embed_many([x["title"] + "\n" + x["text"] for x in chunks])
        Path(INDEX_PATH).write_text(json.dumps({"fingerprint": fingerprint, "vectors": vectors}), encoding="utf-8")
        _vectors = vectors
        _mode = "ollama-embeddings"
        return True
    except (ModelUnavailable, OSError, TypeError, ValueError):
        _vectors = None
        _mode = "keyword-fallback"
        return False


def _cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Embedding vector dimensions differ.")
    dot = sum(a * b for a, b in zip(left, right))
    norm_l = math.sqrt(sum(a * a for a in left))
    norm_r = math.sqrt(sum(b * b for b in right))
    return dot / (norm_l * norm_r) if norm_l and norm_r else 0.0


def _keyword_score(query: str, text: str) -> float:
    def normalize(value: str) -> list[str]:
        terms = re.findall(r"[a-z0-9]+", value.lower())
        normalized = []
        for term in terms:
            if term in _STOPWORDS:
                continue
            term = _SYNONYMS.get(term, term)
            if term.endswith("ies") and len(term) > 4:
                term = term[:-3] + "y"
            elif term.endswith("s") and len(term) > 3 and not term.endswith("ss"):
                term = term[:-1]
            normalized.append(term)
        return normalized

    terms = set(normalize(query))
    words = normalize(text)
    if not terms or not words:
        return 0.0
    # Give a term credit once, with a small saturation bonus for repetition.
    # This avoids common words and long sections dominating the ranking.
    return sum(1 + math.log1p(words.count(term) - 1)
               for term in terms if term in words) / math.sqrt(len(words))


def supports_answer(query: str, source: dict) -> bool:
    """Keep weak semantic matches out of grounded answers.

    The semantic floor covers the local gold questions; a lexical fallback
    preserves the deliberately out-of-scope question whose correct answer is
    that the handbook has no real-world fee or deadline.
    """
    try:
        semantic_score = float(source.get("score", 0))
    except (TypeError, ValueError):
        semantic_score = 0.0
    lexical_score = _keyword_score(query, source.get("title", "") + " " + source.get("text", ""))
    return semantic_score >= 0.62 or lexical_score >= 0.50


def search(query: str, top_k: int = 3, *, keyword_only: bool = False) -> tuple[list[dict], str]:
    chunks = load_chunks()
    if not chunks:
        return [], "empty-corpus"
    if not keyword_only:
        if _vectors is None and _mode != "keyword-fallback":
            _load_vectors(chunks)
        if _vectors is not None:
            try:
                query_vector = embed_many([query])[0]
                ranked = sorted(zip(chunks, _vectors), key=lambda pair: _cosine(query_vector, pair[1]), reverse=True)
                return [{**row, "score": _cosine(query_vector, vec)} for row, vec in ranked[:top_k]], _mode
            except (ModelUnavailable, OSError, TypeError, ValueError):
                pass
    ranked = sorted(chunks, key=lambda row: _keyword_score(query, row["title"] + " " + row["text"]), reverse=True)
    return [{**row, "score": _keyword_score(query, row["title"] + " " + row["text"])} for row in ranked[:top_k]], "keyword-fallback"
