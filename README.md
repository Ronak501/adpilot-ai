# AdPilot AI

AdPilot evaluates campaign evidence, checks spending and placement constraints, and recommends how much budget to allocate or reserve. It includes a Python LangGraph pipeline, an independent SQLite audit and a six-view FastAPI dashboard.

## Run locally

Use Python 3.15. Obtain the authorized [HackerRank challenge dataset](https://github.com/interviewstreet/hackerrank-orchestrate-december26) separately. Place its complete `dataset/` directory beside `code/`. The offline workflow needs no API keys.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r code/requirements.txt
.venv\Scripts\python code/main.py
.venv\Scripts\python -m unittest discover -s code -p "test_[ar]*.py"
.venv\Scripts\python -m uvicorn server:app --app-dir code --host 127.0.0.1 --port 8765
```

Open [the dashboard](http://127.0.0.1:8765). The batch writes output.csv and local evaluation reports. See [implementation notes](code/README.md) for scoring, uncertainty and optional Gemini review. The optional muse_review.py script previews a case locally unless invoked with --send.

The original competition export, comparison archive, transcripts, environment files and credentials stay outside this repository. The submission-specific package.py also needs the original benchmark.md and audit.csv in code/evaluation/. The planner, tests and dashboard run without these two reports.
