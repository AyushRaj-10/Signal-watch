# 05 — Development Plan (Phased Steps)

Target: ~6–8 focused hours. Each phase lists goal, deliverable, and a ready-to-paste
prompt for the coding agent. Do phases in order; don't start Spark work before cleaning
is solid, since Spark logic will be graded on top of clean data quality.

---

## Phase 0 — Setup (≈20 min)

**Goal**: repo skeleton, env, mock server running.

**Deliverable**: folder structure from `04_FOLDER_STRUCTURE.md` created; mock API
running locally and reachable; CSV placed in `data/raw/`.

**Prompt for agent:**
```
Set up the project skeleton exactly as described in docs/04_FOLDER_STRUCTURE.md.
Create empty __init__.py files where needed, a requirements.txt with: pyspark,
fastapi, uvicorn, pydantic, pandas, matplotlib, pyyaml, python-dateutil,
rapidfuzz, pytest, httpx, requests.
Then start the provided mock server per its own instructions and confirm with a
curl/requests call that it returns data. Report back what fields/schema the API
actually returns and what fields the CSV actually has, side by side, so we can
finalize the canonical schema in the next phase.
```

---

## Phase 1 — Ingestion (≈45 min)

**Goal**: pull raw data from both sources into one unified (still dirty) in-memory
representation.

**Deliverable**: `src/ingestion/api_client.py`, `src/ingestion/csv_loader.py`, both
returning a list of dicts (or DataFrame) in one canonical *raw* field naming, e.g.
`{event_id, company_name, event_type, event_date, severity, amount, source, ...}`.

**Prompt for agent:**
```
Implement src/ingestion/api_client.py to fetch all records from the mock API
(handle pagination if present, retry on transient failures with backoff).
Implement src/ingestion/csv_loader.py to load data/raw/events.csv.
Map both sources' fields into one canonical raw schema (define it in
src/cleaning/schema.py as a plain dict/dataclass for now, not yet validated).
Add a `source` field ('api' or 'csv') to every record so we can trace origin.
Write a quick script or test that prints record counts from each source and a
sample of 3 records from each, so we can visually confirm the mapping is right.
```

---

## Phase 2 — Cleaning & Validation (≈90 min) — highest-value phase, don't rush

**Goal**: turn raw records into a validated, normalized dataset; quarantine what
can't be salvaged.

**Deliverable**: `src/cleaning/validators.py`, `src/cleaning/normalizers.py`,
`outputs/quarantine.csv` with reasons.

**Prompt for agent:**
```
Implement normalizers.py:
- parse_date(): accept multiple date formats (ISO, US, EU, with/without time),
  return None if unparseable; flag impossible dates (future dates beyond today,
  epoch 0, year < 1990 or > current year) as invalid rather than silently keeping.
- normalize_company_name(): trim, collapse whitespace, title-case, strip
  punctuation noise, but PRESERVE a raw/original field for audit.
- normalize_amount()/normalize_severity(): coerce to numeric, reject negatives
  (or clip to 0 and flag, per whichever rule we pick), handle currency symbols
  and thousands separators.

Implement validators.py with an explicit list of rules, each returning
(is_valid: bool, reason: str | None):
- required fields present (event_id, company_name, event_date, event_type)
- event_date parses and is in a sane range
- severity/amount within expected bounds
- event_type is in an allowed set (or flag unknowns rather than dropping, your
  call — document the choice)

Wire these into a clean_and_validate(records) function that returns
(clean_records, quarantined_records_with_reasons). Write
outputs/quarantine.csv from the quarantined set. Write unit tests in
tests/unit/test_validators.py and test_normalizers.py covering: bad dates in at
least 3 formats, negative amounts, missing required fields, and at least one
"should survive cleaning" happy path per rule.
```

---

## Phase 3 — Deduplication (≈60–75 min)

**Goal**: collapse duplicate/near-duplicate records with a documented, deterministic
rule.

**Deliverable**: `src/dedup/deduplicator.py`, `outputs/dedup_report.json`.

**Prompt for agent:**
```
Implement deduplication in two passes:
1. Exact-match pass: identical (company_name_normalized, event_type, event_date,
   amount) → keep one, drop rest.
2. Near-duplicate pass: same normalized company name + same event_type + event
   dates within N days of each other (pick N=3, make it configurable) → treat as
   the same underlying event.
Use rapidfuzz (token_sort_ratio) on company name as an extra guard against near-
identical but non-exact name spellings if two candidate records don't match
exactly but are very close (>=90 similarity) and share event_type + close dates.

Define a clear survivorship rule when merging duplicates: prefer the record with
more complete fields (fewest nulls), then prefer 'api' over 'csv' (or the
opposite — pick one and document why), then earliest event_id as final
tiebreaker for determinism.

Write outputs/dedup_report.json listing, per cluster: which record ids were
merged, which one survived, and why. Add tests/unit/test_dedup.py with fixtures
covering: exact dup, near-dup within date window, near-dup name typo, and a
false-positive guard (two different companies with similar names should NOT
merge).
```

---

## Phase 4 — PySpark Processing (≈60 min)

**Goal**: load cleaned/deduped data into Spark, compute company-level aggregates.

**Deliverable**: `src/spark_jobs/spark_session.py`, `src/spark_jobs/pipeline.py`.

**Prompt for agent:**
```
Implement spark_session.py with a factory function get_spark_session(app_name)
using local[*] master and a sane log level (WARN) to keep output clean.

Implement pipeline.py:
- Load the cleaned+deduped records (pandas DataFrame or list of dicts) into a
  Spark DataFrame with an explicit schema (StructType), not schema inference.
- groupBy company_name_normalized and compute: event_count,
  avg(severity_or_amount), max(event_date) as last_event_date,
  countDistinct(event_type) as category_diversity, and a list/array of event
  types if useful for the API detail view.
- Return the aggregated result as a Spark DataFrame, and provide a helper to
  convert it to pandas for the scoring/API layers.
Add an integration-style test that runs this on a small fixture through actual
Spark local mode and asserts the aggregate numbers are correct.
```

---

## Phase 5 — Risk Scoring (≈45 min)

**Goal**: deterministic, explainable per-company risk score.

**Deliverable**: `src/scoring/risk_score.py`, `config/scoring.yaml`.

**Prompt for agent:**
```
Implement risk_score.py per the formula in docs/02_PRD.md section 5 (adjust if
the real brief specifies a different one). Read weights from
config/scoring.yaml. Normalize each raw metric (event_count, avg_severity,
recency, category_diversity) to 0-1 across the company population (min-max),
then combine into a 0-100 score. Return, per company, both the final score AND
the individual normalized component values, so the API/README can show
"why" a company scored how it did. Write tests/unit/test_risk_score.py with
hand-computed expected scores for a small fixed set of companies so the math is
independently verifiable, not just "runs without error."
```

---

## Phase 6 — Persistence, Orchestration, Chart (≈45 min)

**Goal**: wire phases 1–5 together into one runnable pipeline; produce chart.

**Deliverable**: `src/pipeline_runner.py`, `scripts/run_pipeline.sh`,
`outputs/final_dataset.parquet` + `.csv`, `outputs/charts/*.png`.

**Prompt for agent:**
```
Implement src/pipeline_runner.py as the single entrypoint that: ingests →
cleans/validates → dedups → runs Spark aggregation → scores → writes
outputs/final_dataset.parquet and .csv. Log row counts at every stage (raw →
clean → deduped → scored) so a reviewer can see data loss at each step.
Then write a small matplotlib script (in src/scoring or a new
src/reporting/charts.py) that reads final_dataset and produces at least:
(1) a bar chart of top 10 riskiest companies by score, and (2) a histogram of
score distribution across all companies. Save both PNGs to outputs/charts/.
Wrap the whole thing in scripts/run_pipeline.sh as a single command.
```

---

## Phase 7 — REST API (≈60 min)

**Goal**: serve final results.

**Deliverable**: `src/api/main.py` + routes/schemas, `scripts/run_api.sh`.

See `06_API_SPECIFICATION.md` for the exact endpoint contract to implement.

**Prompt for agent:**
```
Implement the FastAPI app per docs/06_API_SPECIFICATION.md. Load
outputs/final_dataset.parquet once at startup (not per-request). Add input
validation via Pydantic, proper 404s for unknown company ids, and pagination on
the list endpoint. Enable /docs. Add tests/integration/test_api.py using
httpx/TestClient covering: list endpoint happy path + pagination, detail
endpoint happy path + 404, and at least one filter/sort query param.
```

---

## Phase 8 — Tests pass, docs, recording (remaining time)

**Goal**: everything runs from a clean clone; README complete; recording made.

**Prompt for agent:**
```
Run `pytest -v` and fix any failures. Run scripts/run_pipeline.sh and
scripts/run_api.sh from a clean checkout to confirm the whole thing works
end-to-end with only the documented commands. Then draft README.md per
docs/07_CODING_STANDARDS.md's README section, explicitly answering the
assignment's 9 required points (insert the real 9 points from the brief here —
do not guess), and listing what was deprioritized and why (e.g. "no
docker-compose", "fuzzy-match dedup limited to company name only", etc).
```

---

## Priority if time runs short

Keep, in this order: cleaning/validation → dedup → Spark aggregation → basic risk
score → basic API (list + detail) → tests for cleaning/dedup/scoring → README.
Cut first, if needed: docker-compose, advanced filtering/sorting on the API,
notebooks, elaborate charts (one chart is enough), fuzzy-match beyond company name.