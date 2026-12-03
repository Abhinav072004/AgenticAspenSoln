# ASPEN.AI — Architecture

## 1. System overview

```
 Browser (Next.js app, React, Tailwind)
   │  same-origin requests to /api/*  (httpOnly session cookie)
   ▼
 Next.js server (Vercel)  ── rewrite /api/* ──►  FastAPI backend (Render / Docker)
                                                   │
             ┌─────────────────────────────────────┼───────────────────────────────┐
             ▼                    ▼                 ▼                ▼              ▼
     PostgreSQL + pgvector   Object storage    LLM providers    Embedding      agentic_aspen
     (users, chats, docs,    (S3-compatible;   (Anthropic,      providers      (sketch → Aspen
      chunks, embeddings,     local disk in     OpenAI-compat.,  (OpenAI-compat, HYSYS/Plus script
      calculations, audit)    dev)              Ollama)          Ollama, hash)   pipeline, Phase 3+)
```

The frontend never talks to an LLM or a database directly and never holds an API key.
All `/api/*` calls go through a Next.js rewrite to the backend, so the browser sees one
origin. That lets the session cookie be `httpOnly` + `SameSite=Lax` with no third-party
cookie problems.

## 2. Repository layout

```
.
├── backend/                 FastAPI service (ASPEN.AI API)
│   ├── app/
│   │   ├── main.py          app factory, middleware, routers
│   │   ├── core/            config, security (bcrypt/JWT), rate limit, logging, errors
│   │   ├── db/              engine/session, portable types (UUID, embedding vector)
│   │   ├── models/          SQLAlchemy ORM models
│   │   ├── schemas/         Pydantic request/response models
│   │   ├── api/             dependencies + route modules
│   │   ├── services/
│   │   │   ├── llm/         provider abstraction (anthropic, openai_compat, ollama)
│   │   │   ├── embeddings.py
│   │   │   ├── documents/   PDF parsing, cleaning, chunking, ingestion
│   │   │   ├── rag/         BM25 + vector hybrid retrieval, rerank, context, citation check
│   │   │   ├── chat.py      copilot orchestration (modes, grounding, streaming)
│   │   │   ├── analytics.py process-data statistics + anomaly detection
│   │   │   └── storage.py   local / S3 file storage
│   │   ├── calculators/     deterministic engineering calculators (Pint units)
│   │   └── domains.py       engineering knowledge taxonomy
│   ├── alembic/             migrations
│   └── tests/
├── frontend/                Next.js 15 (App Router, TypeScript, Tailwind)
├── agentic_aspen/           existing sketch-to-simulation multi-agent pipeline (kept as is)
├── tests/                   tests for agentic_aspen
└── docs/                    architecture, schema, roadmap, plan
```

## 3. Key decisions

| Area | Decision | Why |
|---|---|---|
| Backend | FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic | Python is needed anyway for calculators, PDF parsing, analytics and the existing Aspen pipeline. |
| Database | PostgreSQL 16 + pgvector in prod; SQLite for local dev/tests | One schema for both. A portable `EmbeddingVector` type maps to `vector` on Postgres and JSON on SQLite, so tests run without Docker. |
| Vector search | pgvector cosine distance, filtered by `owner_id` and document set | Per-user libraries are small (10³–10⁵ chunks). Exact search after a user filter is fast enough for the MVP. An HNSW index comes when a fixed embedding dimension is chosen. |
| Retrieval | Hybrid: BM25 (lexical) + vector, fused with Reciprocal Rank Fusion, then a lexical-overlap reranker | Technical text is full of exact terms (HCOALGEN, Peng-Robinson, S/B ratio) that pure embeddings miss. BM25 also keeps retrieval usable with no embedding API. |
| LLM | `LLMProvider` interface: `anthropic`, `openai_compat` (OpenAI, Groq, OpenRouter, Together, vLLM, Ollama `/v1`), `ollama` | Swap models through env vars only. Timeouts, token limits and errors are handled in one place. |
| No LLM configured | API returns a clear `503 llm_not_configured` and the UI says so | No fake answers. Calculators, uploads, retrieval and analytics still work. |
| Embeddings | `EmbeddingProvider`: `openai_compat`, `ollama`, `hash` (deterministic feature hashing) | `hash` is a labeled, dependency-free fallback. Hybrid retrieval keeps quality acceptable without it. |
| Calculations | Deterministic Python functions with Pint unit handling, never the LLM | Numbers must be reproducible and testable. Each result carries equations, steps, assumptions and warnings. |
| Auth | Email + password (bcrypt), JWT carrying a session id stored in `sessions` | httpOnly cookie for the browser, `Authorization: Bearer` for API clients. Logout revokes the session server-side. |
| CSRF | `SameSite=Lax` cookie + required `X-Requested-With` header on cookie-authenticated writes | Simple and effective for a same-origin SPA. |
| Background work | FastAPI `BackgroundTasks` for PDF ingestion, with a `status` field (`processing` → `ready` / `failed`) | No Redis/Celery needed for the MVP. The ingestion function is pure and can move to a worker later. |
| Rate limiting | In-process sliding window per user/IP. Redis backend when `REDIS_URL` is set (Phase 6) | Free-tier friendly. |
| Files | `Storage` interface: local disk (dev), S3-compatible (prod) | Extracted text lives in Postgres, so RAG keeps working even if the original file is unavailable. |

## 4. Copilot request flow

1. `POST /api/conversations/{id}/messages` with `{content, document_ids?}`.
2. The backend loads conversation history (last N turns) and the mode's system prompt (`general`, `research`, `simulation`, `troubleshooting`).
3. If documents are attached to the conversation or the request, hybrid retrieval runs over **only the caller's chunks** for those documents.
4. The context is assembled as numbered sources `[S1] … [Sk]` with filename, page and section. Retrieved text is wrapped as untrusted data, and the system prompt says to ignore instructions inside it.
5. The LLM streams back over SSE: `sources` → `delta`* → `done` (or `error`).
6. Citation verification: every `[Sx]` marker in the answer is checked against the retrieved set. Invalid markers are flagged in the saved message (`citations.invalid`). Each valid citation is stored with its document id, page and snippet.
7. A usage record and the assistant message are saved.

## 5. Security model

- Every resource table carries `owner_id`, and every query filters by the authenticated user. Chunks are denormalized with `owner_id`, so retrieval cannot cross users even by a bug in a join. Data-isolation tests cover this.
- Uploads: extension and magic-byte check (`%PDF-`), size limit (`MAX_UPLOAD_MB`), page limit, parsed in a try/except with PyMuPDF (no JavaScript execution), and stored under random keys, never under user-supplied filenames.
- Secrets only come from the environment. `.env` is git-ignored. In production, the app refuses to start with the default `SECRET_KEY`.
- Error responses never include stack traces. Errors are logged with a request id.
- Audit log entries record login, register, upload, delete and calculation saves.
- Uploaded content is never used for training. LLM calls send only the retrieved snippets.

## 6. Engineering-accuracy rules

- Calculators are labeled **Educational / idealized** or **Screening-level**. None claim validated industrial design.
- Research answers separate *retrieved evidence* (cited), *inference*, *general knowledge* and *not found*.
- Safety, chemical handling and operating advice always carries a "verify with a qualified engineer" notice.
- The product never claims to run Aspen Plus/HYSYS. The `agentic_aspen` pipeline generates scripts that the user runs on a licensed local machine.

## 7. Deployment topology (MVP, free/low cost)

| Component | Service | Notes |
|---|---|---|
| Frontend | Vercel (Hobby) | `API_URL` env var points the rewrite at the backend. |
| Backend | Render web service (Docker) | `/api/health` health check. Runs `alembic upgrade head` on start. |
| Database | Neon Postgres (free) with `pgvector` | `DATABASE_URL`. |
| LLM | Anthropic, or any OpenAI-compatible endpoint | `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`. |
| Files | Cloudflare R2 / S3 (optional) | Falls back to ephemeral local disk. Extracted text is safe in the DB. |
