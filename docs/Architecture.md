# 03 — Architecture

## 1. High-level flow

```
┌───────────────┐     ┌───────────────┐
│  Mock REST API │     │   CSV file     │
│ (local server) │     │ (data/raw/*.csv)│
└───────┬───────┘     └───────┬───────┘
        │  (extract)          │  (extract)
        ▼                     ▼
┌─────────────────────────────────────┐
│         INGESTION LAYER              │
│  api_client.py   csv_loader.py       │
│  → raw records, unified into one     │
│    "raw schema" (pandas/dict list)   │
└───────────────┬───────────────────---┘
                ▼
┌─────────────────────────────────────┐
│     CLEANING & VALIDATION LAYER      │
│  validators.py   normalizers.py      │
│  - schema checks                     │
│  - type coercion (dates, numbers)    │
│  - required-field checks             │
│  - quarantine invalid rows           │
└───────────────┬───────────────────---┘
                ▼
┌─────────────────────────────────────┐
│        DEDUPLICATION LAYER           │
│  deduplicator.py                     │
│  - exact-match pass                  │
│  - fuzzy/near-duplicate pass         │
│  - tie-break + survivorship rule     │
└───────────────┬───────────────────---┘
                ▼
┌─────────────────────────────────────┐
│         PYSPARK PROCESSING LAYER     │
│  spark_session.py   pipeline.py      │
│  - load cleaned/deduped data into    │
│    Spark DataFrame                   │
│  - aggregations per company          │
│    (counts, avg severity, recency,   │
│     category diversity)              │
└───────────────┬───────────────────---┘
                ▼
┌─────────────────────────────────────┐
│         RISK SCORING LAYER           │
│  risk_score.py                       │
│  - normalize component metrics       │
│  - weighted sum → 0-100 score        │
│  - per-company explainability record │
└───────────────┬───────────────────---┘
                ▼
┌─────────────────────────────────────┐
│      PERSISTENCE / OUTPUTS           │
│  outputs/final_dataset.parquet/.csv  │
│  outputs/quarantine.csv              │
│  outputs/dedup_report.json           │
│  outputs/charts/*.png                │
└───────────────┬───────────────────---┘
                ▼
┌─────────────────────────────────────┐
│           REST API LAYER             │
│  FastAPI app (src/api)               │
│  GET /companies                      │
│  GET /companies/{id}                 │
│  GET /companies/{id}/events          │
│  GET /health                         │
└─────────────────────────────────────┘
```

## 2. Layer responsibilities & boundaries

- **Ingestion** knows nothing about cleaning rules — it only fetches and maps raw
  fields into one unified *raw* schema (still allowed to be dirty).
- **Cleaning/validation** never talks to the network or Spark — pure functions over
  in-memory records, easy to unit test.
- **Dedup** operates on already-cleaned records so date/format inconsistency doesn't
  masquerade as a "different" record.
- **Spark layer** is the only place PySpark is imported. Keep it isolated so
  cleaning/dedup/scoring logic can be unit tested without spinning up a Spark session
  (faster tests). Spark is used for the aggregation/company-level rollups and any
  heavier transformations, per the brief's explicit requirement to use PySpark.
- **Scoring** consumes Spark's aggregated output (as a pandas/Spark DataFrame) and is
  a separate, independently testable module — this is deliberate so the formula can be
  unit tested with simple fixture rows, no Spark dependency required for those tests.
- **API layer** only reads persisted output (Parquet/CSV) or, alternatively, re-runs a
  cached in-memory copy at startup — it should not re-run the whole pipeline per
  request.

## 3. Design decisions worth calling out in the README

1. **Why Spark on a small dataset**: because the brief requires it — architecture
   treats Spark as the aggregation/transform engine so the choice is defensible on its
   own merits (explicit schema enforcement, DataFrame transformations, groupBy
   aggregations) even without "big data" scale.
2. **Why separate quarantine output instead of silently dropping bad rows**: auditability
   — a reviewer (or the fictional analyst) can see exactly what was excluded and why.
3. **Why the API reads persisted output instead of running the pipeline live**: keeps
   the API fast/stateless and decouples "data processing" from "serving," which is a
   realistic production pattern.
4. **Why weights for the risk score are config, not hardcoded**: makes the scoring
   auditable/tunable and gives the README something concrete to justify.

## 4. Runtime/deployment shape

- Everything runs locally: mock API (own process) → pipeline script (one-off run) →
  FastAPI app (own process) reading the pipeline's output.
- Optional `docker-compose.yml` with three services (mock-api, pipeline "job" that runs
  once, api) if time allows — otherwise a documented shell/Makefile sequence is
  sufficient and should be preferred if time is short (see `05_DEVELOPMENT_PLAN.md`
  prioritization).

## 5. Tech choices (see `09` in the original outline — consolidated here since we're
doing 8 files)

- **Language**: Python 3.11+
- **Processing**: PySpark (local mode)
- **API**: FastAPI + Uvicorn (auto docs at `/docs`, Pydantic validation for free)
- **Data validation (non-Spark)**: plain Python + `pydantic` models for row-level
  validation, OR pandas-based checks — pick one and be consistent
- **Testing**: `pytest`
- **Chart**: `matplotlib` (simplest, no extra infra) saved as PNG into `outputs/charts/`
- **Config**: YAML (`config/scoring.yaml`, `config/settings.yaml`)
- **Packaging**: `requirements.txt` (or `pyproject.toml` if the agent prefers poetry/uv)