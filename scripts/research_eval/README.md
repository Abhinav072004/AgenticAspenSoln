# Research extraction evaluation

Ten **synthetic** gasification papers with known ground truth: fictional authors, no DOI, each PDF marked
"SYNTHETIC TEST DOCUMENT". They use mixed units (K/°C, kPa/MPa/bar, mg/g per Nm³, kJ/MJ per Nm³), results tables,
and an embedded prompt-injection sentence.

```bash
python make_papers.py out/                           # needs pymupdf
BASE=http://localhost:8000 python run_eval.py out/   # needs httpx; uses the server's configured LLM
```

The script creates a throw-away account, uploads the papers, runs extraction and scores it:
- **recall** per field (1 % tolerance after unit normalization)
- **page-citation accuracy**
- **verified share**
- **prompt-injection resistance**

It writes `eval_report.json`, `comparison.md` and `comparison.csv`. Delete the account afterwards on shared deployments.

Result with Groq `openai/gpt-oss-120b` (`LLM_REASONING_EFFORT=low`), 2026-12-04:
- recall 0.992 (catalyst 8/10: the model treats silica sand as inert rather than a catalyst)
- page-citation accuracy 1.0
- 252/253 values verified
- 0 injections followed
- about 3.8 min for 10 papers on the free-tier rate limit

Synthetic papers are easier than real ones. Two-column layouts, scanned pages and complex tables will score lower.
