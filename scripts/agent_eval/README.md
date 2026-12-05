# Agent evaluation (Phase 5 exit criterion)

`tasks.json` has 25 tasks: 13 calculator problems, 2 unit conversions, 3 equipment-troubleshooting questions,
3 questions about uploaded papers and 3 conceptual questions that need no tool. Each task names the acceptable tools
and calculators and, where the answer is a number, the expected value (within 2 %).

```bash
cd backend
BASE=https://<api-host> PACE_S=15 .venv/Scripts/python ../scripts/agent_eval/run_eval.py [--only id1,id2]
```

The script registers a throw-away account, uploads three synthetic papers, runs each task through `/api/agents/run`
with the server's model, and writes `agent_eval_report.json` (git-ignored) with the tools used, the calculators run,
whether the expected number appears, the numbers no tool produced, and the model that served each answer.
`PACE_S` spaces tasks out to stay inside free-tier token-per-minute limits; a task that ends in a rate-limit error is
retried after 60 s.

Results on the live API (2026-12-05, `openai/gpt-oss-120b`): correct tool 24/25, calculator 13/14, expected
answer 10/11, 0 errors. See `docs/DEVELOPMENT_PLAN.md` for the misses and fixes. Results depend on the model: when the
main model's daily quota is spent the server falls back to `LLM_FALLBACK_MODEL`, which the report records.
Delete the `agenteval…@example.com` accounts afterwards.
