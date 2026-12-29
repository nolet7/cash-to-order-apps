"""Deterministic hashed-term embeddings and passage chunking for retrieval.

These vectors are not produced by a neural model. Each text becomes a fixed-length, L2-normalised vector
of hashed unigrams and bigrams with sublinear term frequency. Cosine similarity then ranks passages by
shared vocabulary, which is what a keyword-first retrieval layer needs. The vectors need no model download
and are identical on every machine, so tests and the seed are reproducible. A learned embedding model can
replace this module behind the same two functions without touching the database layer.
"""
import hashlib
import math
import re
from collections import Counter

DIMENSIONS = 512
MAX_CHUNK_WORDS = 48
_WORD = re.compile(r"[a-z0-9]+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "for", "from", "in", "is", "it", "of", "on", "or", "the",
    "to", "with", "this", "that", "must", "not", "if", "when", "then", "than", "all", "any", "each", "do", "does",
    "their", "they", "we", "our", "you", "your", "one", "no", "so", "but", "was", "were", "will", "be", "been",
    "how", "what", "who", "why", "where", "which",
})


def _stem(word: str) -> str:
    for suffix in ("ies", "ing", "es", "ed", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return word


def tokens(text: str) -> list[str]:
    return [_stem(word) for word in _WORD.findall(text.lower()) if len(word) > 1 and word not in STOPWORDS]


def _slot(term: str) -> int:
    digest = hashlib.blake2b(term.encode("utf-8"), digest_size=4).digest()
    return int.from_bytes(digest, "big") % DIMENSIONS


def embed(text: str) -> list[float]:
    words = tokens(text)
    features = Counter(words)
    features.update(f"{first} {second}" for first, second in zip(words, words[1:]))
    vector = [0.0] * DIMENSIONS
    for term, count in features.items():
        vector[_slot(term)] += 1.0 + math.log(count)
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def to_pgvector(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"


def chunk(content: str) -> list[str]:
    """Split on sentence boundaries into passages of about MAX_CHUNK_WORDS words. No sentence is split."""
    passages: list[str] = []
    current: list[str] = []
    count = 0
    for sentence in _SENTENCE_END.split(content.strip()):
        words = len(sentence.split())
        if current and count + words > MAX_CHUNK_WORDS:
            passages.append(" ".join(current))
            current, count = [], 0
        current.append(sentence)
        count += words
    if current:
        passages.append(" ".join(current))
    return passages
