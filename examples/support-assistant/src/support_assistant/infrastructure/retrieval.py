"""Offline retrieval adapters: a hashing embedder, a vector store, BM25 and hybrid fusion.

They need no network and no model downloads, so tests and demos run anywhere.
In production, replace ``HashingEmbedder`` with a real embedding model and
``InMemoryVectorStore`` with pgvector, Qdrant, OpenSearch...: each is one new
class implementing the same port; ``HybridRetriever`` stays as it is.
"""

import hashlib
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from support_assistant.domain.models import Chunk, ScoredChunk
from support_assistant.domain.ports import Embedder, KeywordIndex, Vector, VectorStore

TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "did", "do", "does", "for", "from",
    "get", "has", "have", "how", "i", "if", "in", "is", "it", "me", "my", "not", "of", "on", "or",
    "our", "the", "to", "we", "what", "when", "where", "which", "who", "why", "will", "with",
    "you", "your",
})  # fmt: skip


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens without stop words, plurals folded ("refunds" -> "refund")."""
    return [fold_plural(t) for t in TOKEN.findall(text.lower()) if t not in STOPWORDS]


def fold_plural(token: str) -> str:
    """Crude stemming that is good enough for English help-center text."""
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):  # noqa: PLR2004
        return token[:-1]
    return token


@dataclass(frozen=True, slots=True)
class HashingEmbedder:
    """Deterministic bag-of-words vectors via feature hashing (no model needed).

    Good enough to demonstrate and test retrieval; it only matches shared words.
    """

    dimensions: int = 512

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """L2-normalised hashed term counts."""
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in tokenize(text):
            digest = hashlib.blake2b(token.encode(), digest_size=4).digest()
            vector[int.from_bytes(digest) % self.dimensions] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]


def cosine(a: Vector, b: Vector) -> float:
    """Cosine similarity of two equal-length vectors."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norms = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norms if norms else 0.0


@dataclass(slots=True)
class InMemoryVectorStore:
    """Brute-force cosine search. Fine for thousands of chunks, not millions."""

    _items: dict[str, tuple[Chunk, Vector]] = field(default_factory=dict)

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Vector]) -> None:
        """Insert or replace by chunk id."""
        for chunk, vector in zip(chunks, vectors, strict=True):
            self._items[chunk.id] = (chunk, vector)

    def search(self, vector: Vector, k: int, tenant: str) -> list[ScoredChunk]:
        """Top ``k`` chunks of ``tenant`` by cosine similarity."""
        scored = [
            ScoredChunk(chunk, cosine(vector, stored))
            for chunk, stored in self._items.values()
            if chunk.tenant == tenant
        ]
        return sorted(scored, key=lambda s: s.score, reverse=True)[:k]


@dataclass(slots=True)
class BM25Index:
    """Okapi BM25 keyword search: exact terms, product codes, error ids."""

    k1: float = 1.5
    b: float = 0.75
    _chunks: dict[str, Chunk] = field(default_factory=dict)
    _terms: dict[str, Counter[str]] = field(default_factory=dict)

    def upsert(self, chunks: Sequence[Chunk]) -> None:
        """Insert or replace by chunk id."""
        for chunk in chunks:
            self._chunks[chunk.id] = chunk
            self._terms[chunk.id] = Counter(tokenize(f"{chunk.title} {chunk.text}"))

    def search(self, query: str, k: int, tenant: str) -> list[ScoredChunk]:
        """Top ``k`` chunks of ``tenant`` with a positive BM25 score."""
        ids = [cid for cid, chunk in self._chunks.items() if chunk.tenant == tenant]
        if not ids:
            return []
        terms = set(tokenize(query))
        average = sum(sum(self._terms[i].values()) for i in ids) / len(ids)
        scored = [ScoredChunk(self._chunks[i], self._score(i, terms, ids, average)) for i in ids]
        hits = [s for s in scored if s.score > 0]
        return sorted(hits, key=lambda s: s.score, reverse=True)[:k]

    def _score(self, chunk_id: str, terms: set[str], ids: list[str], average: float) -> float:
        counts = self._terms[chunk_id]
        length = sum(counts.values())
        score = 0.0
        for term in terms & counts.keys():
            frequency = sum(1 for i in ids if term in self._terms[i])
            idf = math.log(1 + (len(ids) - frequency + 0.5) / (frequency + 0.5))
            tf = counts[term]
            score += (
                idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * length / average))
            )
        return score


@dataclass(frozen=True, slots=True)
class HybridRetriever:
    """Vector + keyword search fused with Reciprocal Rank Fusion (RRF).

    Vectors find paraphrases, BM25 finds exact terms; RRF combines the two
    rankings without having to calibrate their very different scores. A chunk
    counts as relevant only if its BM25 score reaches ``min_keyword_score`` or its
    cosine similarity reaches ``min_similarity``; when nothing is relevant the
    result is empty and the caller says "I don't know" instead of guessing.
    Tune both floors on the eval set: too low lets one shared word ("all")
    through, too high hides real answers.
    """

    embedder: Embedder
    vectors: VectorStore
    keywords: KeywordIndex
    min_similarity: float = 0.35
    min_keyword_score: float = 1.5
    rrf_k: int = 60
    candidates: int = 20

    def retrieve(self, query: str, k: int, tenant: str) -> list[ScoredChunk]:
        """Fused top ``k`` relevant chunks for ``tenant``."""
        vector = self.embedder.embed([query])[0]
        semantic = [
            s
            for s in self.vectors.search(vector, self.candidates, tenant)
            if s.score >= self.min_similarity
        ]
        lexical = [
            s
            for s in self.keywords.search(query, self.candidates, tenant)
            if s.score >= self.min_keyword_score
        ]
        return reciprocal_rank_fusion([semantic, lexical], self.rrf_k)[:k]


def reciprocal_rank_fusion(rankings: Sequence[Sequence[ScoredChunk]], k: int) -> list[ScoredChunk]:
    """Merge rankings: score = sum of 1 / (k + rank) over the lists a chunk appears in."""
    scores: dict[str, float] = {}
    chunks: dict[str, Chunk] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            chunks[item.chunk.id] = item.chunk
            scores[item.chunk.id] = scores.get(item.chunk.id, 0.0) + 1.0 / (k + rank)
    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [ScoredChunk(chunks[cid], scores[cid]) for cid in ordered]
