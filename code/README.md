# AdPilot AI

Extract code.zip into code/ in a fresh checkout. Run from the challenge checkout beside dataset/. Tested on Windows with Python 3.15. The supplied SQLite files stay read-only. No database service or model credentials are required.

## Local setup and reproduction

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r code/requirements.txt
.venv\Scripts\python code/main.py
.venv\Scripts\python -m unittest discover -s code -p "test_[ar]*.py"
.venv\Scripts\python -m uvicorn server:app --app-dir code --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765. The first page load computes 500 baseline decisions and 37 worked examples. Use the campaign filter and case selector to drill down. Budget scenarios and downloads stay local and leave the batch CSV unchanged. With the server running, optional browser tests use Playwright and installed Microsoft Edge. Install playwright in the virtual environment and run code/test_browser.py with that interpreter.

The batch command overwrites root output.csv and code/evaluation/{evaluation.md,usage_report.md,traces.jsonl}. Preserve the code/ layout and supplied dataset/ side by side. Each trace includes the request, retrieved records, calculations, plan, checks and step summaries. The campaign ID identifies the Markdown brief. Development transcripts are separate.

## Method

LangGraph executes the same Python run(q, fraction) API in the batch and FastAPI service. GET /api/overview summarizes independent scenarios. GET /api/plan/{case_id}?percent=70 recomputes a rollout with a 70% ceiling.

Filter deliveries and publication dates at the cutoff. Match outcome event and secondary metric exactly. Withhold immature records. Rank eligible deliveries by outcomes per dollar or contribution efficiency for divisible inventory. Apply shared scope limits, ad and capacity limits, and reserve the unused balance. Recognized block bookings use whole projected outcomes and pick a single eligible option. Recorded tests include each delivery and the original design. New tests are hypotheses and their costs do not reduce rollout reserves. The scenarios are independent and may overlap.

The evaluator checks source retrieval, metric and allocation replay, trace consistency, budget balance, eligibility, caps, secondary arithmetic, comparison and creative references, and test structure. Replay shares code with the planner and cannot detect every systematic error. The sample benchmark compares allocation tuples only. It is a development regression benchmark, not an estimate of unseen performance.

## Creative review and feasibility

clearance.py contains visual observations annotated from supplied stills and sampled original video windows. Terms are matched to current placement notes before ranking. The algorithm also checks the separate Stripe live-mode audit and computes signed test inventory, price, delivery and review timing for supported quote formats. It does not generalize these rules to arbitrary legal or marketing language. The local creative measurements summarize contrast and segment engagement. They do not prove conversion lift. The local strategist uses rule-based replies. Repeated experimental deliveries are pooled for ranking only with compatible scopes and reporting windows, complete reports, and supported assignment. Individual delivery metrics remain separate in the CSV. Noncomparable cohorts stay separate. Check unusual assignment and cohort rules before relying on the result.

## Optional Gemini mode

The default reproducible run above has no API dependency. To run a different, model-assisted batch, supply GEMINI_API_KEY via the environment or an untracked .env beside dataset/. Invoke code/main.py with --gemini-usd followed by a positive estimated USD ceiling. This sends the supplied creatives, briefs and performance evidence to Google. The estimate is not a billing cap. The standard price assumptions for gemini-3.1-flash-lite are in gemini.py. See https://ai.google.dev/gemini-api/docs/pricing . The optional run caches media observations, plan critiques and final evaluations under .adpilot/. A successful batch replaces local results. With a warm cache, --gemini-usd 0 allows replay without new calls. Do not package the cache or credentials.

Use --mode v2 for a text strategist or --mode v3 for multimodal review. The router selects one of comparison, inventory, uncertainty, scenario, copy or (V3 only) media tools. V3 always inspects the creative assets, including gallery cards. The strategist proposes edits and explanations. Python controls all numbers and allocations. A separate stateless V3 judge call sees the plan and source evidence without the strategy discussion. It uses the same model family, so correlated errors remain possible. An audit failure or REVIEW verdict reverts the candidate. The independent table audit runs again on the exported plan. Model outputs can vary, be wrong, or hit quota limits. The interactive server supports a separate user-triggered review with up to two assets and an optional ADPILOT_MODEL override. Keep it on loopback.

After a batch, run code/package.py using the same interpreter to validate records, create code.zip and check a fresh offline reproduction. The package command does not collect chat sessions or upload files.

## Benchmark and audit

Run code/benchmark.py with the same Python interpreter to time the local planner. Optional --mode v2 or --mode v3 requires --gemini-usd and access to Google. These runs print metrics without replacing the export. Measured V1 results are in evaluation/benchmark.md. The original solution and its timing inputs are preserved separately in .adpilot/v1-original in the development checkout. Only that checkout supports --compare-archive. The included audit.csv compares all 500 rows from the two versions. It is historical benchmark data and is not used at inference. The audit reads source tables independently, checks report identity, exposure, budgets, scope, arithmetic, arm membership and selected request-specific constraints. It cannot certify prose or detect every unsupported claim. Worked solutions are read only for evaluation, never as candidate plans.

Confidence labels indicate sensitivity, not calibrated probabilities. A 95% Wilson interval on the observed secondary proportion is descriptive. Missing observations remain unavailable. Explicit minimum outcome gates and worst-case limits control spending when requested. The two fixed-cohort routing scenarios use the request's reconciler handoff alongside a still-pending report. Other pending results are withheld. Sensitivity analysis reruns the baseline at 10% more budget and a one-point tighter limit with signed caps unchanged. It lists unresolved deliveries separately without inventing future values. Decisions assume constant marginal efficiency within approved limits.

The batch includes funnel-only references for benchmarking without treating clicks as conversions. Explicit placement cues are matched to ad wording and catalog metadata. Verify rendered compliance manually. Review flags for generic visual edits or unverified cues in evaluation.md are separate from hard errors. No blind human ratings or live model judgments are available in this export.
