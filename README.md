# SignalWatch — Third-Party Risk Signal Pipeline

A data engineering solution that ingests messy event data from a mock REST API and CSV file, cleans/validates it, deduplicates records, aggregates per-company metrics with PySpark, computes explainable risk scores, and serves results via a FastAPI REST API.

---

## Table of Contents

1. [Setup Instructions](#1-setup-instructions)
2. [Architecture Overview](#2-architecture-overview)
3. [Data Cleaning & Validation Decisions](#3-data-cleaning--validation-decisions)
4. [Deduplication Strategy](#4-deduplication-strategy)
5. [Risk Score Formula](#5-risk-score-formula)
6. [API Documentation](#6-api-documentation)
7. [Testing](#7-testing)
8. [What Was Deprioritized and Why](#8-what-was-deprioritized-and-why)
9. [AI Tools Used](#9-ai-tools-used)
10. [Charts](#10-charts)

---

## 1. Setup Instructions

### Prerequisites

| Tool | Version | Check |
|------|---------|-------|
| Python | 3.9+ | `python3 --version` |
| Java | 17+ (for PySpark) | `java -version` |

**Install Java (macOS):**
```bash
brew install openjdk@17
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export PATH="$JAVA_HOME/bin:$PATH"
```

### From clone to running (5 commands)

```bash
# 1. Create venv and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Run the data pipeline (reads bundled events_api.json + CSV)
./scripts/run_pipeline.sh --no-api

# 3. Run tests
python -m pytest tests/ -v

# 4. Start the REST API
./scripts/run_api.sh
# → http://localhost:8000/docs for Swagger UI
```

**With the mock API** (optional): Start it first with `python mock_api.py`, then run `./scripts/run_pipeline.sh` (without `--no-api`).

---

## 2. Architecture Overview

```
┌───────────────┐     ┌───────────────┐
│  Mock API     │     │  events.csv   │
│  (port 9000)  │     │  (data/raw/)  │
└──────┬────────┘     └──────┬────────┘
       │  paginated fetch     │  csv.DictReader
       ▼                      ▼
┌─────────────────────────────────────┐
│        Ingestion Layer              │
│  api_client.py  │  csv_loader.py   │
│  (retry+backoff)│  (schema mapping) │
└──────────────────┬──────────────────┘
                   ▼
┌─────────────────────────────────────┐
│     Cleaning & Validation Layer     │
│  normalizers.py  │  validators.py   │
│  • 6 date formats    • required fields │
│  • company names     • severity 1-5   │
│  • category mapping  • confidence 0-1 │
│  • country normalization               │
└──────────────┬──────────┬───────────┘
               │          │
       ┌───────┘     quarantine.csv
       ▼
┌─────────────────────────────────────┐
│       Deduplication Layer           │
│  deduplicator.py                    │
│  • exact match (company+cat+desc)   │
│  • near-dup (rapidfuzz ≥85%)        │
│  • deterministic survivorship       │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  PySpark Aggregation (local mode)   │
│  spark_jobs/pipeline.py             │
│  • explicit StructType schema       │
│  • native Spark SQL functions only  │
│  • per-company aggregates           │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│        Risk Scoring Layer           │
│  scoring/risk_score.py              │
│  • configurable weights (YAML)      │
│  • min-max normalization            │
│  • per-component breakdown          │
└──────┬──────────────┬───────────────┘
       ▼              ▼
  ┌──────────┐  ┌──────────────┐
  │ Parquet/ │  │ REST API     │
  │ CSV      │  │ (FastAPI)    │
  │ + Charts │  │ port 8000    │
  └──────────┘  └──────────────┘
```

**Key architectural rules:**
- Only `src/spark_jobs/` imports `pyspark` — all other modules are testable without Spark.
- All config lives in `config/*.yaml` — no hardcoded magic numbers.
- Every judgment call (quarantine, dedup merge) is logged and persisted for audit.

---

## 3. Data Cleaning & Validation Decisions

### Rules applied

| Rule | Action | Records affected |
|------|--------|-----------------|
| Blank/null `company_name` | Quarantine | 2 records |
| Severity outside [1, 5] | Quarantine | 2 records (severity=0, severity=7) |
| Non-numeric severity | Quarantine | 1 record (severity="high") |
| Confidence outside [0.0, 1.0] | Quarantine | 2 records (confidence=1.4, confidence=-0.2) |
| Unparseable date | Quarantine | 1 record (published_at="not-a-date") |

**Total: 8 records quarantined** out of 150 ingested → 142 valid records.

All 8 quarantined records are persisted to `outputs/quarantine.csv` with reasons.

### Normalization decisions

| Field | Transformation | Example |
|-------|---------------|---------|
| Date | 6 formats parsed (ISO 8601, `DD-MM-YYYY`, `July 3, 2026`, etc.) | `29-06-2026` → `2026-06-29 00:00:00` |
| Company name | Strip whitespace, title-case, remove suffixes (Ltd., Inc.) | `"  cobalt  financial  group "` → `"Cobalt Financial Group"` |
| Category | Map variants to 6 canonical names | `"CYBER_SECURITY"` → `"cybersecurity"`, `"financial distress"` → `"financial"` |
| Country | Map abbreviations to full names | `"USA"` → `"United States"`, `"UAE"` → `"United Arab Emirates"` |
| Severity | Coerce string → int, validate range | `"3"` → `3` |
| Confidence | Coerce string → float, validate range | `"0.85"` → `0.85` |

### Concrete before/after example

**Before (raw CSV row):**
```
EVT-1145, Cobalt Financial Group, financial, 0, 0.7, 09-07-2026, uae, ...
```
**After:** Quarantined — severity `0` is below minimum of `1`. Logged to `quarantine.csv`:
```
quarantine_reasons: "severity below minimum: 0 < 1"
```

**Before (raw API record):**
```json
{"company_name": " Helios Semiconductors", "category": "Cyber Security", "country": "uae", "published_at": "20-07-2026"}
```
**After (cleaned):**
```json
{"company_name_normalized": "Helios Semiconductors", "category_normalized": "cybersecurity", "country_normalized": "United Arab Emirates", "published_at_parsed": "2026-07-20T00:00:00"}
```

---

## 4. Deduplication Strategy

### Why `event_id` is unreliable

The mock data has cases where different events share the same `event_id`, and identical events have different IDs. We therefore do **not** use `event_id` as a dedup key.

### Two-pass approach

**Pass 1 — Exact match:** Group records by `(company_name_normalized, category_normalized, description_normalized)`. If all three match exactly, the records are duplicates.

**Pass 2 — Near-duplicate:** Within groups sharing the same `(company, category)`, compare descriptions using `rapidfuzz.fuzz.token_sort_ratio`. If similarity ≥ 85%, merge the groups (with union-find for transitivity).

### Survivorship rule (deterministic)

When multiple records are in a cluster, the survivor is chosen by this priority:

1. **Completeness** — fewer null/empty fields wins
2. **Confidence** — higher `confidence` value wins
3. **Source preference** — `api` preferred over `csv` (API data is typically fresher)
4. **Event ID** — alphabetically earliest as final tiebreak

### Result

**142 valid records → 131 survivors** (11 duplicates removed across 11 clusters).

All merge decisions are persisted to `outputs/dedup_report.json`.

### Concrete example

```
Cluster 8:
  KEPT:   EVT-1137 (api, confidence=0.84, Cedarwood Foods, cybersecurity)
  MERGED: EVT-1076 (api, confidence=0.70, Cedarwood Foods, cybersecurity)
  Reason: Selected EVT-1137; completeness=9/9 fields; confidence=0.84
  Descriptions matched (token_sort_ratio ≥ 85%)
```

---

## 5. Risk Score Formula

Each company receives a score in **[0, 100]** computed from four normalized components:

```
risk_score = 100 × (
    0.30 × freq_norm      +    # Event frequency
    0.30 × sev_norm       +    # Severity × confidence
    0.20 × rec_norm       +    # Recency (how recent the latest event)
    0.20 × div_norm            # Category diversity
)
```

### Component details

| Component | Raw metric | Normalization | Why it matters |
|-----------|-----------|---------------|----------------|
| **Frequency** | `event_count` per company | Min-max across all companies | More events = more risk surface |
| **Severity** | `avg_severity × avg_confidence` | Min-max across all companies | High severity + high confidence = real signal |
| **Recency** | Days since last event | Linear decay: `max(0, 1 - days/180)` | Recent events matter more |
| **Diversity** | Count of distinct categories | Min-max across all companies | Risk across multiple domains is worse |

### Weight justification

Weights are configurable in [`config/scoring.yaml`](config/scoring.yaml):

- **Frequency (0.30)** and **Severity (0.30)** receive equal, highest weight because they directly measure how much and how bad the risk signals are.
- **Recency (0.20)** is important but lower-weighted because older events still contribute to the company's risk profile.
- **Diversity (0.20)** captures breadth of risk — a company with events across cybersecurity, financial, and legal is arguably riskier than one with repeated events in a single category.

These weights are **judgment-based defaults**, deliberately tunable. Changing them in `config/scoring.yaml` requires zero code changes.

### Score range on this dataset

- **Highest:** 86.0 (Cobalt Financial Group — 10 events, high severity, very recent)
- **Lowest:** 31.1
- **Mean:** 56.1 | **Median:** 54.2

---

## 6. API Documentation

The API auto-generates interactive documentation at **http://localhost:8000/docs** (Swagger UI) and **http://localhost:8000/redoc**.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Liveness check |
| `GET` | `/stats` | Aggregate dataset statistics |
| `GET` | `/companies` | List companies (paginated, sortable, filterable) |
| `GET` | `/companies/{id}` | Company detail with full score breakdown |
| `GET` | `/companies/{id}/events` | Individual events for a company |

### Query parameters for `GET /companies`

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `page` | int | 1 | Page number (1-indexed) |
| `page_size` | int | 20 | Results per page (max 100) |
| `sort_by` | enum | `risk_score` | `risk_score`, `event_count`, or `company_name` |
| `order` | enum | `desc` | `asc` or `desc` |
| `min_score` | float | — | Minimum risk score filter |
| `max_score` | float | — | Maximum risk score filter |
| `q` | string | — | Case-insensitive company name search |

### Example request/response

```bash
curl "http://localhost:8000/companies?page_size=2&sort_by=risk_score&order=desc"
```

```json
{
  "page": 1,
  "page_size": 2,
  "total": 24,
  "results": [
    {
      "company_id": "cobalt-financial-group",
      "company_name": "Cobalt Financial Group",
      "risk_score": 86.0,
      "event_count": 10,
      "last_event_date": "2026-07-23",
      "category_diversity": 3
    },
    {
      "company_id": "obsidian-mining",
      "company_name": "Obsidian Mining",
      "risk_score": 84.8,
      "event_count": 8,
      "last_event_date": "2026-07-21",
      "category_diversity": 4
    }
  ]
}
```

### Company detail includes score breakdown

```bash
curl "http://localhost:8000/companies/cobalt-financial-group"
```

```json
{
  "company_id": "cobalt-financial-group",
  "company_name": "Cobalt Financial Group",
  "risk_score": 86.0,
  "score_breakdown": {
    "frequency_component": 1.0,
    "severity_component": 0.8778,
    "recency_component": 0.9839,
    "diversity_component": 0.5,
    "weights_used": {
      "w_frequency": 0.3,
      "w_severity": 0.3,
      "w_recency": 0.2,
      "w_diversity": 0.2
    }
  },
  "event_count": 10,
  "category_diversity": 3,
  "event_categories": ["financial", "fraud_reputation", "leadership"]
}
```

---

## 7. Testing

### How to run

```bash
source .venv/bin/activate

# Unit tests only (fast, no Spark/Java needed)
python -m pytest tests/unit/ -v

# All tests (unit + integration)
python -m pytest tests/ -v
```

### What's covered

| Test file | Module | Tests | What it covers |
|-----------|--------|-------|----------------|
| `test_normalizers.py` | `cleaning/normalizers.py` | 57 | All 6 date formats, company name edge cases, all category variant→canonical mappings, country normalization, severity/confidence boundaries |
| `test_validators.py` | `cleaning/validators.py` | 16 | All 8 invalid record types from the dataset (blank company, severity 0/7/"high", confidence 1.4/-0.2, "not-a-date"), plus happy paths and `clean_and_validate` integration |
| `test_dedup.py` | `dedup/deduplicator.py` | 9 | Exact duplicates, near-duplicate merge, false-positive guard (different companies not merged), survivorship rule (completeness, confidence, source, tiebreak) |
| `test_risk_score.py` | `scoring/risk_score.py` | 15 | Hand-crafted 4-company fixture with known rankings, min-max normalization, recency decay, score range validation, determinism |
| `test_api.py` | `api/` | 12 | Health, list (pagination/sort/filter/search), detail (happy + 404), events, stats |
| | | **136 total** | **All passing** |

### What's not covered and why

- **PySpark pipeline unit tests**: Testing Spark transformations in isolation would require a Spark session (slow, ~5s startup). The pipeline is verified end-to-end by the integration test and the pipeline runner itself. The aggregation logic uses only native Spark SQL functions (no UDFs), which are well-tested by Spark itself.
- **CSV loader edge cases**: The CSV format is stable and well-defined. The loader is exercised in every pipeline run.
- **API client retry logic**: Would require mocking HTTP responses with specific status codes. The retry logic is straightforward exponential backoff — tested manually against the mock API.

---

## 8. What Was Deprioritized and Why

The brief states: *"a smaller, reliable, well-tested, and clearly documented solution is more valuable"*. The following were intentionally deprioritized:

| Feature | Status | Rationale |
|---------|--------|-----------|
| Docker/docker-compose | Skipped | Adds complexity without value for a local-run case study. A 5-command setup documented in the README achieves the same result. |
| Persistent database | Skipped | Files (Parquet + CSV) are sufficient for the dataset size. Adding PostgreSQL would be over-engineering. |
| API authentication | Skipped | Not required by the brief. Would add boilerplate without demonstrating data engineering skills. |
| Distributed Spark | Skipped | Local mode is expected — the dataset is small. Cluster configuration would be premature. |
| ML-based risk scoring | Skipped | A documented deterministic formula is explicitly what's expected. ML would obscure explainability. |
| Real-time/streaming | Skipped | Batch pipeline is sufficient per the brief. |
| Near-dup: description-only similarity without matching company+category | Skipped | Would create false-positive merges across different companies. The `(company, category)` constraint is conservative and correct. |

---

## 9. AI Tools Used

This project was built with assistance from **Google Gemini (Antigravity IDE agent)**.

| Area | How AI was used |
|------|-----------------|
| **Project scaffolding** | Generated folder structure, `__init__.py` files, config templates, `.gitignore` |
| **Boilerplate code** | FastAPI route/schema setup, Spark session factory, CLI argument handling |
| **Normalizer/validator logic** | AI-generated initial implementations, reviewed and adjusted for correctness against the actual data (especially date parsing edge cases, category variant mapping, timezone-aware datetime handling) |
| **Deduplication** | Survivorship rule logic and union-find for transitive near-dup merges — generated by AI, manually verified against expected dedup counts |
| **Test scaffolding** | Test structure and parametrized test cases generated by AI, with test fixtures hand-designed to verify specific behaviors (e.g., the 4-company scoring fixture with known rankings) |
| **Bug fixes** | Python 3.9 compatibility issues (PEP 604 type syntax), timezone-aware vs naive datetime comparison — AI diagnosed and fixed |
| **README/documentation** | This README was drafted with AI assistance; all technical content verified against actual pipeline outputs |

All cleaning, dedup, and scoring logic was reviewed against real data outputs to ensure correctness. The pipeline produces deterministic, verifiable results (150 → 142 valid → 131 deduped → 24 companies scored).

---

## 10. Charts

Generated automatically by the pipeline into `outputs/charts/`.

### Top 10 Highest-Risk Companies

![Top 10 riskiest companies by risk score](outputs/charts/top_companies_risk_score.png)

### Risk Score Distribution

![Risk score distribution across all companies](outputs/charts/risk_score_distribution.png)

---

## Pipeline Summary

```
Stage 1: Ingestion     →  150 records (90 API + 60 CSV)
Stage 2: Validation    →  142 valid, 8 quarantined
Stage 3: Dedup         →  131 survivors (11 duplicates removed)
Stage 4: Spark         →  24 company aggregates
Stage 5: Scoring       →  Risk scores: 31.1 – 86.0
Stage 6: Persistence   →  Parquet + CSV + charts
Stage 7: API           →  http://localhost:8000/docs

Total pipeline time: ~10 seconds
```

### Output files

| File | Description |
|------|-------------|
| `outputs/final_dataset.parquet` | 24 scored companies (Parquet) |
| `outputs/final_dataset.csv` | Same data in CSV |
| `outputs/events_clean.parquet` | 131 cleaned/deduped events |
| `outputs/quarantine.csv` | 8 rejected records with reasons |
| `outputs/dedup_report.json` | 11 dedup cluster decisions |
| `outputs/charts/*.png` | 2 charts |
