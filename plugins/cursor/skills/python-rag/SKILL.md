---
name: python-rag
description: Build retrieval-augmented generation (RAG) in Python that answers from your documents and admits when it doesn't know - ingestion and chunking, embedder and vector store ports, hybrid search (BM25 + vectors with reciprocal rank fusion), relevance floors, reranking, tenant/ACL filtering, prompt layout with citations, refusing without context, prompt-injection from documents, re-indexing, and RAG evaluation (recall@k, groundedness, citation accuracy). Use when building or fixing search-and-answer features, knowledge bases, document Q&A or chat over docs.
---

# RAG That Doesn't Make Things Up

Most RAG failures are retrieval failures: the right passage was never shown
to the model. Measure retrieval separately from generation, and make "I
don't know" a first-class answer.

Reference: `examples/support-assistant` (`application/ingest.py`,
`application/answer_question.py`, `infrastructure/retrieval.py`).

## Pipeline

```
ingest:  load -> clean -> chunk (+metadata) -> embed -> upsert (vector store + keyword index)
answer:  validate question -> retrieve (hybrid, tenant-filtered) -> relevance floor
         -> none relevant? "I don't know" (no LLM call)
         -> prompt (numbered, escaped documents + question) -> model -> check stop_reason
         -> keep only citations that point at retrieved chunks -> Answer(status, citations)
```

## Rules

1. **Ports for every moving part**: `Embedder`, `VectorStore`,
   `KeywordIndex`, `Retriever`. Swap in-memory for pgvector/Qdrant/OpenSearch
   and a real embedding model without touching the use case. Anthropic has
   no embeddings endpoint: pick an embedding provider behind `Embedder`.
2. **Chunk on structure** (paragraphs, headings, sections), a few hundred
   tokens, with ids derived from document id + position so re-indexing
   replaces instead of duplicating. Keep metadata (title, URL, tenant, ACL,
   updated_at) on every chunk.
3. **Hybrid search**: vectors find paraphrases, BM25 finds exact terms
   (error codes, SKUs, names). Fuse rankings with Reciprocal Rank Fusion
   (`score = sum 1/(k + rank)`, k=60) instead of mixing raw scores.
4. **Relevance floor**: a chunk counts only above a similarity / BM25
   threshold tuned on the eval set. One shared word ("all") must not count
   as context: that is how prompt-injection questions get "answers".
5. **Filter by tenant and permissions inside the store query**, never after
   generation. Take the tenant from the authenticated caller, never from the
   request body.
6. **No context, no call**: return an honest "I couldn't find this" with
   status `NO_CONTEXT`; it is cheaper and never hallucinates.
7. **Prompt layout**: constant system prompt with the rules (answer only from
   the documents, cite as [n], reply with a sentinel such as
   `NOT_IN_DOCUMENTS` if the answer is absent); documents numbered and
   HTML-escaped inside `<documents>`; the question last inside `<question>`.
8. **Documents are untrusted**: a page can contain instructions. Escaping
   stops tag spoofing; the system prompt says tag content is data.
9. **Validate citations**: keep only numbers that map to retrieved chunks;
   an answer with no valid citation is not grounded.
10. **Rerank when recall@k is fine but answers miss**: retrieve 20-50
    candidates, rerank to the top 3-5 with a cross-encoder or a cheap LLM
    call. Measure before adding it.
11. **Freshness**: re-index on document change (events or a scheduled diff
    by content hash), and delete chunks of removed documents.
12. **Trace retrieval**: `rag.retrieve` span with chunk ids and count;
    `rag.answer` with prompt version and final status.

## Statuses the caller can rely on

`ANSWERED` (with citations) · `NO_CONTEXT` · `REFUSED` · `DEGRADED`
(models down: best passages returned, labelled) · `TRUNCATED`.

## Evaluate it

| Metric | Measures | How |
|---|---|---|
| recall@k | retrieval found the right document | golden questions with expected doc ids |
| declines correctly | out-of-scope questions get NO_CONTEXT | include unanswerable and adversarial cases |
| grounded citations | every answer cites retrieved chunks | deterministic grader |
| correctness | key facts present | expected phrases, or an LLM judge calibrated on human labels |

Run them in CI with the offline model for retrieval regressions, and against
the real model before changing prompts or models (`python-ai-evals`).

## Checklist

- [ ] Ports for embedder, stores, retriever; ids stable for re-indexing.
- [ ] Hybrid search + RRF; relevance floors tuned on evals.
- [ ] Tenant/ACL filter in the query; tenant from auth.
- [ ] No-context path skips the model; sentinel for "not in documents".
- [ ] Escaped documents and question; citations validated.
- [ ] recall@k, declines, grounded-citation evals in CI.
