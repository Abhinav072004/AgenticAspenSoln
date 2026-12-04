# ASPEN.AI

**The AI intelligence platform for chemical & process industries.**

[![ASPEN.AI CI](https://github.com/Abhinav072004/AgenticAspenSoln/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhinav072004/AgenticAspenSoln/actions/workflows/ci.yml)
[![Lint](https://github.com/Abhinav072004/AgenticAspenSoln/actions/workflows/lint.yml/badge.svg)](https://github.com/Abhinav072004/AgenticAspenSoln/actions/workflows/lint.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

**Live:** https://aspen-ai-eight.vercel.app (free tier; the API may take 30–60 s to wake after idle).

ASPEN.AI connects research, engineering knowledge, verified calculations, process-simulation guidance
and plant data analysis in one workspace for chemical, petroleum and process engineers, researchers and students.

| Module | Status | What it does |
|---|---|---|
| **AI Copilot** | ✅ MVP | Streaming engineering answers (principles → equations → assumptions → steps → limitations) with Markdown, LaTeX and tables. Modes: Engineering, Research, Simulation, Troubleshooting. History, rename, delete, Markdown export. |
| **Research Intelligence** | ✅ Phase 2 | PDF upload, parsing, section-aware chunking and hybrid BM25 + vector retrieval, with answers that cite paper and page `[S#]`. **Multi-paper comparison tables**: AI-extracted parameters, each verified against the PDF text and linked to its page, with units normalized by Pint. Markdown/CSV export, literature-review drafts and Crossref DOI metadata. On a 10-paper synthetic gasification set: 99% recall, 100% page-citation accuracy, prompt injection rejected (`scripts/research_eval`). |
| **Engineering Calculators** | ✅ 33 tools | Deterministic Python with Pint units, covering:<br>• **Fluids**: Reynolds, Darcy–Weisbach/Colebrook, pump power, NPSHa, orifice, control-valve Cv, multistage compressor<br>• **Heat transfer**: LMTD and the 1–2 F factor, HX duty/area, ε-NTU, overall U, tube-side h (Gnielinski), conduction, radiation<br>• **Thermodynamics**: Peng–Robinson EOS (Z, density, fugacity, H departure), Antoine, gas density, Raoult, Rachford–Rice flash<br>• **Separations**: FUG, McCabe–Thiele with diagram, Kremser/NTU<br>• **Reactions**: Arrhenius, CSTR/PFR, CSTRs in series, adiabatic ΔT, van 't Hoff K<br>• **Economics**: cost scaling with CEPCI, NPV/IRR<br>Plus charts, sensitivity sweeps, a unit converter, and Markdown/print reports. Every calculator has known-answer tests. |
| **Process Simulation Assistant** | ✅ guidance + results analysis | Simulation-mode copilot for Aspen Plus, HYSYS and DWSIM (property methods, HCOALGEN/DCOALIGT, RYIELD+RGIBBS, convergence). **Results analysis**: upload an Aspen Plus `.rep` (experimental parser) or an exported stream table (CSV/XLSX). You get run messages, overall and per-block mass balances, and consistency checks. It does **not** run simulators. The local [sketch-to-simulation pipeline](docs/SKETCH2SIMULATION.md) (`agentic_aspen/`) generates Aspen COM scripts for licensed machines. |
| **Industrial Intelligence** | ✅ Phase 4 | • **Process-data screening**: statistics, trends, robust-z anomalies<br>• **Multivariate monitoring**: PCA Hotelling T² and SPE with F/χ² limits, Isolation Forest cross-check, events with variable contributions<br>• **Predictive maintenance** (*experimental*): trend to threshold with an uncertainty range, CUSUM level shifts<br>• **Equipment knowledge base**: 8 equipment types, 5 interactive troubleshooting trees linked to the calculators and the copilot<br>• **Validated** on labeled synthetic faults (CI) and the public NAB machine-temperature failure series (`scripts/industrial_eval`)<br>No live plant connections. |
| **AI Agents** | 🗺 Phase 5 | Tool-calling orchestrator over the modules above. |

## Architecture

```
Browser ──/api/*──► Next.js 15 (Vercel) ──rewrite──► FastAPI (Render, Docker) ──► PostgreSQL + pgvector (Neon)
                                                            └──► LLM provider (Anthropic / OpenAI-compatible / Ollama)
```
Details: [ARCHITECTURE](docs/ARCHITECTURE.md) · [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md) · [ROADMAP](docs/ROADMAP.md) · [DEVELOPMENT_PLAN](docs/DEVELOPMENT_PLAN.md) · [DEPLOYMENT](docs/DEPLOYMENT.md)

```
backend/     FastAPI app (auth, copilot, RAG, calculators, analytics), Alembic migrations, pytest suite
frontend/    Next.js + TypeScript + Tailwind app, Vitest suite
agentic_aspen/  sketch → Aspen HYSYS / Aspen Plus multi-agent script generator (existing research pipeline)
scripts/e2e/ browser end-to-end journey test
docs/        architecture, schema, roadmap, plan, deployment
```

## Local development

**Prerequisites:** Python 3.11+, Node 20.9+ (22 recommended). Optionally Docker, and Ollama for a free local LLM.

```bash
# Backend
cd backend
python -m venv .venv && .venv/Scripts/activate      # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
cp .env.example .env                                 # set LLM_PROVIDER etc. (see below)
alembic upgrade head                                 # creates aspen_dev.db (SQLite) or migrates Postgres
uvicorn app.main:app --reload --port 8000            # API docs: http://localhost:8000/api/docs

# Frontend (second terminal)
cd frontend
npm install
npm run dev                                          # http://localhost:3000  (proxies /api to :8000)
```

**LLM options** (`backend/.env`):

| Provider | Settings |
|---|---|
| Anthropic | `LLM_PROVIDER=anthropic` `LLM_MODEL=claude-sonnet-5-5` `LLM_API_KEY=…` |
| OpenAI-compatible (OpenAI, Groq, OpenRouter, Together, vLLM) | `LLM_PROVIDER=openai_compat` `LLM_BASE_URL=…/v1` `LLM_MODEL=…` `LLM_API_KEY=…` (production uses Groq `openai/gpt-oss-120b`) |
| Local Ollama (free) | `LLM_PROVIDER=ollama` `LLM_MODEL=qwen3.5:4b` |
| None | `LLM_PROVIDER=none`: the copilot says it is not configured. Everything else works. |

**Full stack with Docker:** `docker compose up --build` starts Postgres + pgvector, the API and the web app on http://localhost:3000.

## Tests

```bash
cd backend && python -m pytest -q && ruff check app tests            # 128 tests: auth, isolation, uploads, RAG, citations, calculators, chat, analytics
TEST_DATABASE_URL=postgresql://… python -m pytest -q                   # same suite on PostgreSQL + pgvector
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
python -m pytest -q                                                    # (repo root) agentic_aspen pipeline tests
```
CI (`.github/workflows/ci.yml`) runs all of the above, plus Postgres migrations, `alembic check` and Docker builds.

## Engineering accuracy & safety

- Numbers come from tested deterministic functions, never from the LLM. Known-answer tests use textbook values.
- Research answers separate cited evidence, inference, general knowledge and "not found". Uploaded text is treated as untrusted data.
- Outputs carry "verify with a qualified engineer" guidance. ASPEN.AI never claims to run Aspen or to connect to live plants.
- Uploaded documents are private per account and never used for training.

## License

Apache-2.0. Includes code from [Sketch2Simulation](https://github.com/OptiMaL-PSE-Lab/Sketch2Simulation) (MIT); see [LICENSE-Sketch2Simulation-MIT](LICENSE-Sketch2Simulation-MIT). Not affiliated with AspenTech.
