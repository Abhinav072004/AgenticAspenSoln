# ASPEN.AI — Product Roadmap

| Phase | Theme | Milestones | Exit criteria |
|---|---|---|---|
| 0 | Discovery & planning | Repo audit, architecture, schema, roadmap, plan | Docs merged |
| 1 ✅ | **Working MVP** | Auth, dashboard, domain taxonomy, AI Copilot (streaming, history, modes), PDF upload + RAG with citations, 10+ calculators, projects, document library, basic process-data analytics, responsive UI, Docker, CI, deployment | A new user can register, chat, upload a paper, get a cited answer, run and save a calculation, and come back to history, all on the public URL |
| 2 ✅ | Research Intelligence | Multi-paper comparison tables with per-cell citations, parameter extraction with unit normalization, collections, literature-review drafts, library search, Markdown/PDF export, OpenAlex/Crossref metadata enrichment (authorized APIs only) | The 10-paper gasification comparison works with verifiable page citations |
| 3 ✅ | Engineering Workspace | Calculator library ×3 (distillation, absorption, HX design, compressors, VLE with real-gas EOS), unit converter, charts, calculation reports, simulation-report analysis (Aspen `.rep`/CSV), **sketch-to-simulation via `agentic_aspen`** (script generation only; the user runs it locally) | Calculators validated against textbook examples |
| 4 ✅ | Industrial Intelligence | Trend analysis, multivariate anomaly detection (Isolation Forest, PCA-T²), equipment knowledge base, troubleshooting trees, experimental predictive-maintenance models | Analytics validated on public datasets, predictions labeled experimental |
| 5 ✅ | AI Agents | Tool-calling orchestrator (calculators, retrieval, analytics as tools), then specialized agents only where measured gains appear | Orchestrator picks the correct tool on an evaluation set |
| 6 🟡 | SaaS & Enterprise | ✅ Plans and daily usage limits, admin dashboard, API keys, self-hosted Docker Compose. ⏳ Stripe/Razorpay, organization workspaces, SSO | First paying users (needs a payment provider account) |

## Known technical risks

1. **LLM cost and quality.** Small local models give weak answers and weak citation discipline. Mitigation: provider abstraction, citation verification and an evaluation set (Phase 2).
2. **PDF extraction quality.** Two-column layouts, equations and scanned papers. Mitigation: PyMuPDF block ordering. OCR (Tesseract) is opt-in in Phase 2.
3. **Free-tier limits.** Render free instances sleep (cold start ≈ 30–60 s) and have 512 MB RAM, so there are no local embedding models in prod. Neon free is 0.5 GB. Upgrade path is documented.
4. **Aspen integration.** COM automation needs a licensed Windows machine. The product generates scripts and analyzes reports. It does not run Aspen in the cloud.
5. **Engineering liability.** Clear labeling, documented assumptions and qualified-engineer verification notices.
