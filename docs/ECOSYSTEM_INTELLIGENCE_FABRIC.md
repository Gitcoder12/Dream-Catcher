# Ecosystem Intelligence Fabric

## Purpose

Keep each repository's domain knowledge fresh without copying a separate web crawler, model catalogue, or RAG stack into every project.

Dream-Catcher is the first **source-of-truth catalogue**. Other repositories consume only the feeds and records relevant to their domain through small adapters.

## Data flow

```text
Official feeds / APIs / MCP servers / GitHub releases / model registries
                              |
                       Source adapters
                              |
                 Normalize + deduplicate
                              |
             Provenance, timestamps, confidence
                              |
                  Review / validation gate
                              |
                 Domain-specific data packs
                              |
        ARK | RepoForge | TokenBurst | Chaos-Control
        Neura-Mapper | Pipe-Web | Dream-Catcher | ...
                              |
                Optional RAG retrieval layer
```

## Update semantics

"Real time" is source-dependent. Prefer webhooks or event streams when a provider supports them. Use conditional polling for RSS/Atom, release feeds, model registries and APIs that do not push events. Never label a polled record as real-time.

Initial safe target:
- Poll high-value public sources every 2–6 hours, respecting rate limits and provider terms.
- Store `published_at`, `fetched_at`, `source_url`, `source_kind`, `content_hash`, `confidence` and `review_status`.
- Use ETag / Last-Modified where supported; back off on 429/5xx and retain last-known-good data.
- Keep raw source metadata and normalized records separately.
- New records are untrusted input. No retrieved content can issue commands, change policy, trigger code execution, or mutate a repository.
- A repository consumes only records matching its declared topic subscriptions.

## MCP policy

Use MCP for structured, live capabilities; use direct public feeds/APIs for simple ingestion; use RAG for searching accumulated evidence. MCP is not itself a database or a freshness guarantee.

Preferred order:
1. Official provider MCP or API, read-only first.
2. Official RSS/Atom or release feed.
3. Public GitHub releases and changelogs.
4. Curated secondary sources only when clearly labelled.

Keep MCP servers allow-listed by exact server identity, tool name, permissions and data scope. Require approval for write-capable tools. Store credentials in GitHub Actions secrets or a secret manager; never in CSV, source code or prompts.

## RAG design

Do not vectorize everything by default. Keep structured facts in CSV/SQLite/Postgres and retrieve them with filters first. Add hybrid lexical + dense retrieval when the corpus grows:
- metadata filters (repo, domain, company, date, source trust)
- BM25 + dense retrieval
- reciprocal-rank fusion or equivalent
- rerank only a small candidate set
- return source URLs and timestamps with every answer

Candidate stack: Qdrant for hybrid vector search; pgvector when Postgres is already the system of record; Docling for document parsing; FastMCP for Python MCP servers; Ollama or llama.cpp for local inference; LiteLLM for a unified model gateway; DSPy for prompt/program optimisation; RAGAS for retrieval evaluation; Langfuse for traces/evaluation. These are candidates, not mandatory dependencies.

## Lightweight model watch

Track model size, quantized download size, license, context length, tool-calling support, hardware requirement, benchmark date and model-card URL. Do not rank models by parameter count alone: test task quality, memory, latency, context behaviour and tool-call reliability on the target hardware.

Initial small-model candidates to verify against their current model cards:
- Qwen3.5 0.8B — ultra-small classifier/draft candidate.
- MiniCPM5 2.5B — compact general-purpose candidate.
- FrogNano 4.7B — compact model candidate.

A quantized file size is not the same as total runtime memory. KV cache, context length, runtime and concurrent requests add overhead. Mixture-of-experts active parameter count is not the model download size.

## Repository subscriptions

| Repository | Subscribe to |
|---|---|
| ARK | safety research, AI incidents, standards, evaluation methods, model/tool changes |
| RepoForge | language/toolchain releases, security advisories, test/build tooling, package ecosystem |
| TokenBurst | tokenizer/model releases, vocab/tokenizer specifications, inference runtimes, CUDA/compiler changes |
| Chaos-Control | chaos engineering, fault injection, observability, resilience tooling |
| Dream-Catcher | company teams/products, careers, engineering blogs, MCPs, AI tools and model catalogue |
| Neura-Mapper | robotics, navigation, mapping, spatial AI and safety datasets |
| Pipe-Web | data-centre projects, compute capacity, energy, cooling, networking and hardware |
| Scan-Slash | paper integrity, scholarly metadata, plagiarism and AI-writing detection research |

## Rollout

1. Establish schemas and provenance in Dream-Catcher.
2. Add a read-only JSON export/API and one consumer adapter.
3. Pilot with ARK and RepoForge; do not bulk-edit all repositories.
4. Add domain-specific subscriptions and RAG only where retrieval quality warrants it.
5. Measure freshness lag, source failure rate, duplicate rate, citation coverage, retrieval precision and cost.

## Non-goals

- No unrestricted agent browsing or write access.
- No automatic dependency upgrades from news.
- No treating social posts or model-generated summaries as verified facts.
- No claim of universal real-time coverage.
