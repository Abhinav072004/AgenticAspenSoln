# ASPEN.AI — Development Plan & Checklist

## First end-to-end journey (must work before anything else)

Register → log in → dashboard → new Copilot conversation → ask a ChemE question (streamed)
→ upload a PDF → ask about it → cited answer with page numbers → run the LMTD calculator
→ save the result → log out/in → conversation, document and calculation are still there.

## Phase 1 checklist

### Backend
- [x] Project skeleton, config via env, structured logging, request ids, error handling
- [x] SQLAlchemy models + Alembic migration (SQLite + Postgres/pgvector)
- [x] Auth: register, login, logout (session revocation), me, profile update, email-verification token flow (dev mailer logs link)
- [x] Rate limiting (auth + chat + upload)
- [x] Engineering domain taxonomy endpoint
- [x] LLM provider abstraction (anthropic, openai_compat, ollama) with streaming, timeouts, errors
- [x] Embedding provider abstraction (openai_compat, ollama, hash fallback)
- [x] Conversations + messages CRUD, rename, delete, Markdown export
- [x] Streaming chat (SSE) with modes and document grounding
- [x] PDF upload validation, parsing, metadata, chunking, embedding (background)
- [x] Hybrid retrieval (BM25 + vector + RRF + rerank), owner-scoped
- [x] Citation verification
- [x] Structured paper summary (LLM)
- [x] Calculators (Pint, steps, assumptions, warnings) + save/list/delete
- [x] Projects CRUD with linked conversations/documents/calculations
- [x] Process-data analytics (CSV/XLSX stats + z-score/IQR anomalies)
- [x] Health endpoint, audit log, usage records
- [x] Tests: auth, isolation, uploads, RAG, citations, calculators, chat (fake LLM), analytics

### Frontend
- [x] Landing page, login, register
- [x] App shell: sidebar nav (11 sections), theme toggle, responsive/mobile drawer
- [x] Dashboard (AI input, quick tools, recents, domains)
- [x] Copilot: conversation list, streaming, Markdown + KaTeX + tables, citations, attach docs, rename/delete/export
- [x] Research library: upload, status, metadata, summary, ask about document
- [x] Calculators directory + dynamic forms + results (equations, steps, warnings) + save
- [x] Process Simulation assistant (simulation-mode copilot + workflow guides)
- [x] Industrial Intelligence (process-data upload, stats, anomaly chart)
- [x] AI Agents page (roadmap status, honest labeling)
- [x] Projects, My Documents, History, Settings (profile, domains)

### DevOps
- [x] Dockerfiles (backend, frontend), docker-compose (Postgres+pgvector)
- [x] GitHub Actions: backend lint/tests, frontend lint/typecheck/tests/build, agentic_aspen tests
- [x] Deploy: Neon + Render + Vercel (2026-12-04; see docs/DEPLOYMENT.md)
- [x] Browser E2E journey script (14 checks, passing locally against real Ollama)
- [x] Production verification on public URL (E2E 14/14 on https://aspen-ai-eight.vercel.app, 2026-12-04)

## Phase 2 checklist: Research Intelligence

- [x] Extraction templates (gasification, catalysis & kinetics) with canonical units
- [x] LLM extraction with verbatim quotes; deterministic verification (exact or fuzzy quote match, number in quote, wrong-excerpt correction, single-row match for shortened table quotes)
- [x] Prompt-injection defence: instruction-like source text is rejected even when quoted exactly
- [x] Unit normalization with Pint (K/°C, kPa/MPa/atm, fraction/%, mg–g/Nm³, kJ–MJ/Nm³, kcal/kJ per mol, h⁻¹); unconvertible units are flagged, never guessed
- [x] Comparison table API and UI: page link per value, quote tooltip, evidence highlighted on the page, unverified values hidden by default
- [x] Export: Markdown and CSV (long format with quote, page and verification)
- [x] Literature-review copilot mode (more excerpts, spread across papers; structured draft with citations)
- [x] Crossref DOI metadata enrichment (DOI only is sent; mismatching records ignored)
- [x] Provider rate-limit handling (HTTP 429 retry with retry-after) and `LLM_REASONING_EFFORT`
- [x] Citation normalization for bare and full-width markers
- [x] Evaluation: 10 synthetic gasification papers with ground truth (`scripts/research_eval`)
- [ ] OCR for scanned PDFs (opt-in): deferred; needs a Tesseract layer that doesn't fit Render's free 512 MB
- [ ] Nested collections: deferred; projects group papers today

## Phase 3 checklist: Engineering Workspace

- [x] 17 new calculators (33 total) with known-answer tests:
  - Peng–Robinson reproduces n-butane P_sat at 350 K within 3 %
  - Antoine gives water's normal boiling point
  - the remaining values are hand-calculated (Kremser, F factor, Gnielinski, compressor, NPV/IRR, …)
- [x] Calculator charts (McCabe–Thiele diagram, NPV profile, CSTR series) with legend and data-table view
- [x] Sensitivity sweep endpoint and panel for any numeric input and output
- [x] Unit converter (21 quantities, Pint, offset temperatures, exact lbmol)
- [x] Printable calculation report (print/PDF layout) alongside the Markdown export
- [x] Simulation-results analysis:
  - stream tables (CSV/XLSX, units column or units in labels, From/To rows)
  - Aspen Plus `.rep` run messages, blocks, convergence lines and stream section (experimental)
  - mass balances and consistency checks
- [ ] Sketch-to-simulation in the web app: `agentic_aspen` is still CLI-only. Its agents are wired to Ollama through LangChain, so the in-app version needs a provider adapter and a vision-capable model (next milestone)
- [ ] VLE with binary interaction parameters / mixture EOS (later)

## Phase 4 checklist: Industrial Intelligence

- [x] Multivariate monitoring (`/api/industrial/multivariate`):
  - PCA on a standardized baseline (95 % variance)
  - Hotelling T² (F limit) and SPE (Box χ² limit)
  - Isolation Forest (scikit-learn, lazy-loaded)
  - alarm events (≥ 3 consecutive) with T²/SPE contributions
- [x] Experimental predictive maintenance (`/api/industrial/maintenance`):
  - linear/exponential trend fit with p-value
  - no prediction when the trend isn't significant or points the wrong way
  - time to threshold with a ±2σ range
  - CUSUM change point with a permutation p-value
- [x] Equipment knowledge base (8 types) and 5 troubleshooting decision trees; tests check tree integrity and calculator links
- [x] Synthetic labeled benchmark (8 correlated sensors, 3 faults incl. a correlation break) in CI. Results on seeds 1/4/7:
  - step faults: ≥ 95 % detected, zero delay
  - univariate z-score catches < 15 % of the correlation break
  - root cause in the top-2 contributors
  - false-alarm rate < 8 %
- [x] Public-data validation, NAB `machine_temperature_system_failure` (`scripts/industrial_eval/run_nab.py`):
  - 4/4 labeled windows detected by both the univariate and multivariate methods
  - about 3 % false alarms outside the windows
- [x] UI: Industrial tabs, demo datasets, T²/SPE charts with limits, contribution bars, maintenance chart, tree walker with copilot hand-off
- [ ] Live historian connections (OPC UA / PI): out of scope until security review
- [ ] Dynamic PCA for strongly autocorrelated data (raises per-sample false alarms; events mitigate it)

## Phase 3 addendum: sketch to simulation in the app

- [x] `/api/sketch/analyze`: vision model (`SKETCH_VISION_MODEL`, production Groq `qwen/qwen3.8-27b`) -> description -> flowsheet JSON (text model) -> deterministic script
- [x] Deterministic normalization: id sanitizing, kinds limited to the template tables, mixers before single-inlet units, splitters after single-outlet units, streams reclassified by their endpoints
- [x] Components from the `agentic_aspen` catalog (1,838 components, 11 mixture recipes); the templates are copied unchanged and a test keeps them in sync
- [x] Image text cannot become code: every value goes through `repr()` (tested with an injection payload)
- [x] `/api/sketch/generate`: edit the flowsheet and regenerate without AI; switch HYSYS / Aspen Plus
- [x] `scripts/sketch/eval_sketch.py` on `images/cs1-cs4.png`: 4/4 pass, and all 8 generated scripts run on the fake win32com
- [x] Live browser check `scripts/e2e/sketch_check.mjs`: 9/9
- [ ] Execution on a licensed HYSYS / Aspen Plus: not possible on the server; COM names stay version dependent

## Phase 5 checklist: AI Agents

- [x] Orchestrator with native function calling (Groq/OpenAI) and a JSON-action protocol for other providers; recovery when gpt-oss puts the action in its reasoning channel
- [x] 7 tools: find/describe/run calculator, unit conversion, document search (cited `[S#]`), extracted paper parameters, equipment knowledge
- [x] Guardrails: 6-call budget, tool errors returned to the model, citation verification, numbers-grounding check (scientific notation aware), one push back to a calculator when a numeric problem is answered by hand
- [x] Runs saved as `agent` conversations; Agents page with the step timeline, sources and grounding notes
- [x] Quota fallback: `LLM_FALLBACK_MODEL` takes over when the main model's daily quota is spent; each answer records the model that served it
- [x] Evaluation (`scripts/agent_eval`, 25 tasks) on the live API with `openai/gpt-oss-120b`: correct tool 24/25, calculator 13/14, expected answer 10/11, 0 errors. The two misses (Reynolds: right calculator, answer written as 1.12 × 10⁵ and not parsed; NPSH: computed by hand) were fixed. On a 10-task rerun: Reynolds passed on 120b. NPSH and CSTR ran on the fallback `gpt-oss-20b` after the 120b daily quota ran out, and both failed there.
- [x] Live browser check `scripts/e2e/agents_check.mjs`: 7/7, after fixing a production crash (an effect returned the Promise from `scrollIntoView`)
- [ ] Specialized sub-agents: not added; no measured gain yet over one orchestrator

## Phase 6 checklist: SaaS & Enterprise

- [x] Plans (Free / Pro / Team) with rolling 24-hour limits on AI requests and uploads; admins are exempt; `PLAN_LIMITS_ENABLED`
- [x] Personal API keys (`ak_…`, SHA-256 hashed, shown once, revocable, per-plan count); keys skip the cookie CSRF check but cannot manage keys or use the admin API
- [x] Admin dashboard (`ADMIN_EMAILS` or role `admin`): users, active users, AI requests per day and kind, tokens per model, user search, plan changes, deactivation
- [x] Migration `0003` (users.plan, api_keys) tested up/down; `alembic check` clean
- [x] Self-hosting: `docker compose up --build` (see README)
- [ ] Payments (Stripe / Razorpay): needs the founder's merchant account and keys
- [ ] SSO (Google / Microsoft / SAML): needs an identity-provider app registration
- [ ] Organization workspaces with shared projects (tables exist; sharing rules and UI not built)

## Conventions
- Backend: `ruff` lint, `pytest`. Every calculator ships with known-answer tests.
- Frontend: ESLint, `tsc --noEmit`, Vitest.
- Commits: small and focused. `.env` is never committed.
