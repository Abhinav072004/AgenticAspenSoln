# Browser E2E: first user journey

Verifies 14 checks: landing, register, dashboard, calculator + save, PDF upload/processing, hybrid search,
grounded AI answer with citations, persistence after re-login, cross-account isolation, mobile layout,
graceful validation errors, and process-data analytics.

```bash
cd scripts/e2e
npm install --no-save playwright-core
python make_fixtures.py .            # writes paper.pdf and plant.csv (needs pymupdf, pandas)
BASE=http://localhost:3000 node journey.mjs .     # or BASE=https://<production-domain>
# CHROME=/path/to/chrome  if Chrome is not at the default Windows path
```
Check 7 needs a configured LLM. Screenshots are written next to the fixtures.
