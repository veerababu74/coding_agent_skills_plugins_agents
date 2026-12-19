"""Use case: chunk, embed and index documents.

Re-running it is safe: chunk ids are derived from the document id and position,
so the stores replace old chunks instead of duplicating them.
"""

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from opentelemetry import trace

from support_assistant.domain.models import Chunk, Document
from support_assistant.domain.ports import Embedder, KeywordIndex, VectorStore

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


@dataclass(frozen=True, slots=True)
class ParagraphChunker:
    """Packs whole paragraphs into chunks of at most ``max_chars``.

    Splitting on paragraphs keeps sentences intact, which makes chunks easier to
    cite and to read in a trace. A paragraph longer than ``max_chars`` becomes
    its own chunk rather than being cut mid-sentence.
    """

    max_chars: int = 800

    def split(self, document: Document) -> list[Chunk]:
        """Return the document's chunks in order."""
        return [
            Chunk(f"{document.id}#{index}", document.id, document.title, text, document.tenant)
            for index, text in enumerate(self._pack(paragraphs(document.text)))
        ]

    def _pack(self, parts: Iterable[str]) -> Iterable[str]:
        current = ""
        for part in parts:
            if current and len(current) + len(part) + 2 > self.max_chars:
                yield current
                current = part
            else:
                current = f"{current}\n\n{part}" if current else part
        if current:
            yield current


def paragraphs(text: str) -> list[str]:
    """Non-empty paragraphs, whitespace trimmed."""
    return [part.strip() for part in text.split("\n\n") if part.strip()]


class IngestDocuments:
    """Index documents into both the vector store and the keyword index."""

    def __init__(
        self,
        embedder: Embedder,
        vectors: VectorStore,
        keywords: KeywordIndex,
        chunker: ParagraphChunker | None = None,
    ) -> None:
        """Inject the stores; the same embedder must be used for queries."""
        self._embedder = embedder
        self._vectors = vectors
        self._keywords = keywords
        self._chunker = chunker or ParagraphChunker()

    def execute(self, documents: Sequence[Document], batch_size: int = 64) -> int:
        """Index ``documents`` and return the number of chunks written."""
        with tracer.start_as_current_span("rag.ingest") as span:
            chunks = [chunk for doc in documents for chunk in self._chunker.split(doc)]
            for start in range(0, len(chunks), batch_size):
                batch = chunks[start : start + batch_size]
                self._vectors.upsert(batch, self._embedder.embed([c.text for c in batch]))
                self._keywords.upsert(batch)
            span.set_attribute("rag.documents", len(documents))
            span.set_attribute("rag.chunks", len(chunks))
            logger.info(
                "indexed documents", extra={"documents": len(documents), "chunks": len(chunks)}
            )
            return len(chunks)
