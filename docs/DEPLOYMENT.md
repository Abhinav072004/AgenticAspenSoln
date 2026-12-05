# ASPEN.AI — Deployment Guide

Target MVP topology. Every service has a free tier.

| Component | Service | Why |
|---|---|---|
| Frontend | **Vercel** (Hobby) | Native Next.js. The `/api/*` rewrite proxies to the backend, so cookies stay first-party. |
| Backend | **Render** web service (Docker, free) | Uses `backend/Dockerfile` and runs migrations on boot. `render.yaml` blueprint included. |
| Database | **Neon** Postgres (free) with `pgvector` | Serverless Postgres. Run `CREATE EXTENSION vector` (the first migration does this automatically). |
| LLM | **Anthropic** API, or any OpenAI-compatible provider (Groq, OpenRouter, …) | Set by env vars. No code change needed. |
| Files (optional) | Cloudflare R2 / S3 | Render's free disk is ephemeral. Extracted text lives in Postgres, so RAG keeps working without it. Only the "Open PDF" link needs persistent storage. |

## Current production deployment (verified 2026-12-05)

| Component | Where | Notes |
|---|---|---|
| Web app | https://aspen-ai-eight.vercel.app | Vercel project `aspen-ai`, deployed with the CLI from `frontend/` (`vercel deploy --prod`). Git auto-deploy is not connected yet. |
| API | https://aspen-ai-api-sw0h.onrender.com (`/api/health`) | Render service `aspen-ai-api`, free plan, Ohio region, auto-deploys from `feature/aspen-ai-mvp`. |
| Database | Neon project `aspen-ai`, branch `production` (us-east-2) | Postgres with pgvector 0.8.7. Linked locally with `neon init`; `neon.ts` holds the branch policy. |
| LLM | Groq `openai/gpt-oss-120b` (`LLM_PROVIDER=openai_compat`), fallback `openai/gpt-oss-20b`, vision `qwen/qwen3.8-27b` | Free tier: about 8k tokens/min and 200k tokens/day per model; the vision model allows 1k output tokens/min. |

Verification: `/api/health` returns `database: ok` both directly and through the Vercel proxy. CORS allows only the Vercel origin. The browser E2E (`scripts/e2e/journey.mjs`) passes 14/14 against the public URL. Test accounts were deleted afterwards.

## 1. Database (Neon)
1. Create a project at neon.tech, region close to the Render region.
2. Copy the connection string (`postgresql://…?sslmode=require`).

## 2. Backend (Render)
1. Render → **New → Blueprint** → select this GitHub repo. It reads `render.yaml`.
2. Fill the `sync: false` variables:
   - `DATABASE_URL`: the Neon string
   - `CORS_ORIGINS` and `FRONTEND_URL`: `https://<your-vercel-domain>`
   - `LLM_PROVIDER=anthropic`, `LLM_MODEL=claude-sonnet-5-5`, `LLM_API_KEY=<key>`
     (or `LLM_PROVIDER=openai_compat`, `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=…`, `LLM_API_KEY=…`)
   - optional: `LLM_FALLBACK_MODEL`, `LLM_REASONING_EFFORT=low`, `SKETCH_VISION_MODEL` (sketch to simulation), `ADMIN_EMAILS` (admin dashboard), `PLAN_LIMITS_ENABLED`
3. Deploy, then check `https://<service>.onrender.com/api/health` → `{"status":"ok","database":"ok"}`.

## 3. Frontend (Vercel)
1. Vercel → **Add New Project** → import the repo → **Root Directory: `frontend`**.
2. Environment variable: `API_URL=https://<service>.onrender.com`. Rewrites are resolved at build time, so redeploy after changing it.
3. Deploy, then open the site, register, and run the verification checklist below.

## 4. Production verification checklist
Run the browser E2E script (`scripts/e2e/journey.mjs`, see its README) with `BASE=https://<your-domain>`, plus these manual checks:
website opens · register/login · dashboard · `/api/health` through the proxy · AI answer streams ·
PDF upload reaches `ready` · grounded answer shows citations with pages · calculator values ·
history persists after re-login · second account cannot see the first account's data · mobile layout · errors are friendly.

## Known free-tier limits
- Render free instances sleep after 15 minutes idle, so the first request takes ~30–60 s. Upgrade to Starter ($7/mo) for demos.
- Render free RAM is 512 MB: keep `MAX_UPLOAD_MB` ≤ 20.
- Vercel proxied requests have a time limit. Long LLM answers stream, which keeps the connection active.
- Rate limiting is in-process (single instance). Add Redis before scaling to more than one backend instance.

## Secrets
Never commit `.env`. Production refuses to start without a 32+ character `SECRET_KEY` and `COOKIE_SECURE=true`.
Rotate `SECRET_KEY` to invalidate all sessions.
