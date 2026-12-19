from support_assistant.application.ingest import IngestDocuments, ParagraphChunker
from support_assistant.domain.models import Chunk, Document, ScoredChunk
from support_assistant.infrastructure.retrieval import (
    BM25Index,
    HashingEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    cosine,
    reciprocal_rank_fusion,
    tokenize,
)

DOCS = [
    Document(
        "refunds",
        "Refund policy",
        "Refunds arrive within 5 business days.\n\nGift cards are final.",
    ),
    Document("shipping", "Shipping", "Express shipping costs 15 dollars."),
    Document("secret", "Internal", "Refunds for partner accounts use form R-9.", tenant="acme"),
]


def indexed() -> HybridRetriever:
    embedder, vectors, keywords = HashingEmbedder(), InMemoryVectorStore(), BM25Index()
    IngestDocuments(embedder, vectors, keywords).execute(DOCS)
    return HybridRetriever(embedder, vectors, keywords, min_keyword_score=0.1)


def ids(results: list[ScoredChunk]) -> list[str]:
    return [r.chunk.document_id for r in results]


def test_finds_the_relevant_document() -> None:
    assert ids(indexed().retrieve("how long do refunds take", 2, "public"))[0] == "refunds"


def test_never_returns_another_tenants_chunks() -> None:
    retriever = indexed()
    assert "secret" not in ids(retriever.retrieve("refunds partner form", 5, "public"))
    assert ids(retriever.retrieve("refunds partner form", 5, "acme")) == ["secret"]


def test_returns_nothing_for_unrelated_questions() -> None:
    assert indexed().retrieve("weather in paris tomorrow", 3, "public") == []


def test_reindexing_does_not_duplicate() -> None:
    embedder, vectors, keywords = HashingEmbedder(), InMemoryVectorStore(), BM25Index()
    ingest = IngestDocuments(embedder, vectors, keywords)
    ingest.execute(DOCS)
    ingest.execute(DOCS)
    assert len(keywords.search("refunds", 10, "public")) == 1


def test_chunker_keeps_paragraphs_whole() -> None:
    doc = Document("d", "T", "aaaa\n\nbbbb\n\ncccccccccc")
    chunks = ParagraphChunker(max_chars=10).split(doc)
    assert [c.text for c in chunks] == ["aaaa\n\nbbbb", "cccccccccc"]
    assert [c.id for c in chunks] == ["d#0", "d#1"]


def test_embedder_is_deterministic_and_normalised() -> None:
    first, second = HashingEmbedder(64).embed(["refund money", "refund money"])
    assert first == second
    assert abs(cosine(first, first) - 1.0) < 1e-9


def test_cosine_of_zero_vector_is_zero() -> None:
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_tokenize_drops_stopwords_and_folds_plurals() -> None:
    assert tokenize("How do Refunds work for the class?") == ["refund", "work", "class"]


def test_bm25_on_empty_tenant() -> None:
    assert BM25Index().search("anything", 3, "public") == []


def test_rrf_rewards_chunks_found_by_both() -> None:
    a, b, c = (ScoredChunk(Chunk(x, x, x, x), 1.0) for x in "abc")
    fused = reciprocal_rank_fusion([[a, b], [b, c]], k=60)
    assert [s.chunk.id for s in fused] == ["b", "a", "c"]
