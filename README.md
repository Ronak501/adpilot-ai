# AdPilot AI

**Campaign budget planning with Python, LangGraph, and FastAPI**

AdPilot turns campaign briefs, delivery reports, and creative restrictions into a spending plan for each market. Every plan lists the funded ads, the money held back, and the records behind the decision. The default workflow runs locally without API keys. AdPilot recommends how to spend the budget and never places ads.

[Quick start](#quick-start) · [Dashboard tour](#dashboard-tour) · [Features](#features) · [Architecture](#architecture) · [Evaluation](#evaluation)

![AdPilot overview showing 30 campaigns, recommended spend, reserves, and a comparison of campaign budgets](docs/screenshots/overview.png)

*The overview summarizes 500 independent decisions from the HackerRank Orchestrate December 2026 challenge. Each request has its own budget.*

## Quick start

Use **Python 3.15** (tested with 3.15.0) and Git. The FastAPI server serves the dashboard directly, so there is no frontend build step.

### 1. Get the code and data

```sh
git clone https://github.com/Ronak501/adpilot-ai.git
cd adpilot-ai
```

**The dataset is required for the dashboard, batch run, and tests.** Obtain the complete `dataset/` folder from the [official challenge repository](https://github.com/interviewstreet/hackerrank-orchestrate-december26) using your authorized access. Copy it into the project root, keeping the original file names and subfolders.

```text
adpilot-ai/
├── code/
│   ├── main.py
│   ├── server.py
│   └── web/
└── dataset/
    ├── campaign_briefs/
    ├── media/
    ├── marketing_requests.csv
    ├── sample_marketing_requests.csv
    ├── sample_output.csv
    ├── output.csv
    └── *.sqlite                 # All eight databases
```

### 2. Install dependencies and start the dashboard

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r code/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server:app --app-dir code --host 127.0.0.1 --port 8765
```

**macOS or Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r code/requirements.txt
python -m uvicorn server:app --app-dir code --host 127.0.0.1 --port 8765
```

Open **[localhost:8765](http://127.0.0.1:8765)**. The first load computes the baseline plans and checks the worked examples. Subsequent requests reuse cached results. Press `Ctrl+C` to stop the server.

## Dashboard tour

### Why a more expensive ad won

Select **All campaigns → case_93 → Budget Optimizer**. The California placement requires a dark phone in the creative. The silver version costs less per outcome ($7.04 versus $9.51), but it fails that requirement. A third ad ran outside the eligible market. AdPilot allocates the available **$155** to the approved dark-device ad.

![Budget Optimizer for case 93 showing the rollout ceiling, $155 allocation to ad 214, and reasons for rejecting the alternatives](docs/screenshots/budget-optimizer.png)

Try lowering the rollout ceiling to **50%**. The plan funds $77.50 and leaves $77.50 in reserve. The slider changes only the scenario in the dashboard. It leaves the batch CSV untouched.

### Check the evidence

Open **Evaluation Lab** for the same request. Follow the execution timeline, expand the decision trace, and compare a larger budget with a tighter secondary limit. The confidence indicators highlight cases where a small sample or incomplete reporting could affect the decision.

<details>
<summary>View the Evaluation Lab screenshot</summary>

![Evaluation Lab showing the selected case's budget, evidence and eligibility checks alongside its execution timeline](docs/screenshots/evaluation-lab.png)

</details>

## Features

| View | What you can do |
| --- | --- |
| Overview | Filter campaigns and compare available, recommended, and unallocated budgets. |
| Campaign Explorer | Inspect the client brief, delivery locations, qualifying outcomes, and source IDs. |
| AI Strategist | Ask about a specific ad, a pending report, or the reason for a spending decision. Local answers use rules and the current trace. |
| Budget Optimizer | Adjust the rollout ceiling, inspect placement caps, and download a plan as JSON. |
| Creative Studio | Compare copy, images, and video alongside recorded A/B results and proposed tests. |
| Evaluation Lab | Inspect validation results, 95% Wilson intervals, and alternative scenarios. |

## Architecture

The dashboard and batch runner share one Python decision workflow. LangGraph passes the request, evidence, allocations, and checks between five stages.

```mermaid
flowchart TD
    UI["Browser dashboard"] --> API["FastAPI"]
    API --> Brief
    CLI["Batch runner"] --> Brief
    subgraph Planner["LangGraph decision workflow"]
        Brief["Read client brief"] --> Evidence["Retrieve reports at cutoff"]
        Evidence --> Rank["Compare markets and allocate budget"]
        Rank --> Plan["Explain decisions and propose tests"]
        Plan --> Check["Validate plan"]
    end
    Data[("CSV requests, SQLite reports and media")] --> Evidence
    Check --> Response["Interactive plan and scenarios"]
    Check --> Audit["Independent batch audit"]
    Data --> Audit
    Audit --> Files["CSV, decision traces and reports"]
```

- **Evidence.** [engine.py](code/engine.py) joins requests, scopes, deliveries, and reports. It applies the decision cutoff and distinguishes a confirmed zero from an unavailable result.
- **Allocation.** [decision.py](code/decision.py) and [clearance.py](code/clearance.py) evaluate uncertainty and placement conditions. The planner ranks eligible options by cost per outcome, net value, or projected qualifying outcomes. It applies shared caps, capacity limits, and supported whole-booking rules before assigning spend.
- **Experiments.** [inventory.py](code/inventory.py) checks whether both test arms fit the remaining budget, available inventory, and reporting deadline when those terms are supplied.
- **Verification.** [audit.py](code/audit.py) separately reads the source tables to check the final records, including report identity, arithmetic, eligibility, and comparison arms.

The allocator assumes historical efficiency holds within approved spending limits. Greedy ranking can miss the global optimum when bookings interact. A placement match inferred from wording or a filename still warrants a visual check.

## Evaluation

Run these commands from the project root using the virtual environment. In PowerShell, replace `python` with `.\.venv\Scripts\python.exe`.

```sh
python -m unittest discover -s code -p "test_[ar]*.py"
python code/main.py
```

The batch overwrites the following generated files. It reads the supplied `dataset/output.csv` only as a header template.

| Output | Contents |
| --- | --- |
| `output.csv` | One allocation plan per request, including reserve, metrics, comparisons, and citations |
| `code/evaluation/traces.jsonl` | Retrieved evidence, tool steps, sensitivity scenarios, and validation results |
| `code/evaluation/evaluation.md` | Per-request verdicts and qualitative review flags |
| `code/evaluation/usage_report.md` | Model calls, tokens, and estimated inference cost |

### Reference run

| Check | Result |
| --- | ---: |
| Automated regression and adversarial tests | 64 passed |
| Exact allocation matches on worked examples | 37 / 37 |
| Scored requests passing automated checks | 500 / 500 |
| Requests flagged for qualitative review | 62 |
| External model calls in the default run | 0 |

The 37 worked examples informed development. The 500 scored requests have no published answer labels in the dataset. A plan can pass the arithmetic and evidence checks while still needing creative review.

## Optional model review

The [hybrid workflow](code/hybrid.py) supports Gemini-assisted planning and multimodal review. The separate [Muse helper](muse_review.py) previews a single request locally by default. Live review sends selected campaign data to the provider and may incur charges. Keep credentials in environment variables or an ignored local `.env` file.

See [implementation notes](code/README.md) for model configuration, benchmarking, and packaging requirements. This source repository excludes the challenge dataset, credentials, development transcripts, and submission archives.
