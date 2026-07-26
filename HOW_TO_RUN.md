# How to Run — SignalWatch

## Prerequisites

| Tool | Version | Check |
|------|---------|-------|
| Python | 3.9+ | `python3 --version` |
| Java | 17+ | `java -version` |
| pip | any | `pip --version` |

### Install Java (if missing)

```bash
# macOS (Homebrew)
/opt/homebrew/bin/brew install openjdk@17

# Then set JAVA_HOME (add to ~/.zshrc for persistence)
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export PATH="$JAVA_HOME/bin:$PATH"
```

---

## Step 1 — Create Virtual Environment & Install Dependencies

```bash
cd signalwatch-case-study
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Step 2 — Run the Data Pipeline

```bash
# Make sure JAVA_HOME is set, then:
./scripts/run_pipeline.sh --no-api
```

> The `--no-api` flag reads from the bundled `events_api.json` file directly.  
> To fetch from the mock API instead, first start the mock server (Step 4), then run without the flag.

**What it does (in ~10 seconds):**

```
Stage 1: Ingestion    → 150 records (90 API + 60 CSV)
Stage 2: Validation   → 142 valid, 8 quarantined
Stage 3: Dedup        → 131 survivors (11 duplicates removed)
Stage 4: Spark        → 24 company aggregates
Stage 5: Scoring      → Risk scores (31.1 – 86.0)
Stage 6: Persistence  → Parquet + CSV files
Stage 7: Charts       → 2 PNG charts
```

**Output files created:**

| File | Description |
|------|-------------|
| `outputs/final_dataset.parquet` | Scored companies (Parquet) |
| `outputs/final_dataset.csv` | Scored companies (CSV) |
| `outputs/events_clean.parquet` | Cleaned events |
| `outputs/quarantine.csv` | 8 rejected records with reasons |
| `outputs/dedup_report.json` | Dedup decisions audit trail |
| `outputs/charts/top_companies_risk_score.png` | Top 10 riskiest companies bar chart |
| `outputs/charts/risk_score_distribution.png` | Score distribution histogram |

---

## Step 3 — Start the REST API

```bash
./scripts/run_api.sh
```

> **Requires:** Pipeline must be run first (Step 2) so that `outputs/final_dataset.parquet` exists.

The API starts on **http://localhost:8000**.

| URL | Description |
|-----|-------------|
| http://localhost:8000/docs | Swagger UI (interactive) |
| http://localhost:8000/redoc | ReDoc (readable) |
| http://localhost:8000/health | Health check |
| http://localhost:8000/stats | Dataset statistics |
| http://localhost:8000/companies | List companies (paginated) |
| http://localhost:8000/companies/{id} | Company detail + score breakdown |
| http://localhost:8000/companies/{id}/events | Company events |

**Example API calls:**

```bash
# List top 5 companies by risk score
curl "http://localhost:8000/companies?page_size=5&sort_by=risk_score&order=desc"

# Get detail for a specific company
curl "http://localhost:8000/companies/cobalt-financial-group"

# Filter companies with score >= 70
curl "http://localhost:8000/companies?min_score=70"

# Search by name
curl "http://localhost:8000/companies?q=helios"
```

---

## Step 4 — (Optional) Run Mock API Server

```bash
source .venv/bin/activate
python mock_api.py
```

Starts on **http://localhost:9000**. Then run the pipeline without `--no-api`:

```bash
./scripts/run_pipeline.sh
```

---

## Step 5 — Run Tests

```bash
source .venv/bin/activate

# Unit tests only (no Java/Spark needed)
python -m pytest tests/unit/ -v

# All tests (unit + integration, needs pipeline output)
python -m pytest tests/ -v
```

**Current results: 136/136 passing.**

---

## Quick Start (TL;DR)

```bash
# One-time setup
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

# Set Java (required for Spark)
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"

# Run pipeline → Start API
./scripts/run_pipeline.sh --no-api
./scripts/run_api.sh

# Open http://localhost:8000/docs in browser
```
