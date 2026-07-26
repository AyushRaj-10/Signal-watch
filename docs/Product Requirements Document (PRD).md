# 02 — Product Requirements Document (PRD)

> ⚠️ Written from your task description, not the original brief. Validate field names
> and exact scoring rules against the real PDF/CSV/mock API before finalizing.

## 1. Users / audience

- Primary: the assignment reviewer, evaluating engineering judgment, code quality,
  data reasoning, and communication (README + recording).
- Secondary (in-universe): a fictional risk/compliance analyst who would consume the
  REST API to see which companies carry elevated risk based on public event history.

## 2. Inputs

### 2.1 Mock API (started locally, e.g. `python mock_server/app.py` on `localhost:8080`)
Expected to expose something like:
- `GET /events` → paginated list of event records
- Possibly `GET /events/{id}` for a single record
- Records likely include: event id, company name/id, event type/category, event date,
  severity/amount, source, description, status.

### 2.2 CSV file
A static export of similar/overlapping event records, likely with **different column
names/casing/formats** than the API — this mismatch is intentional and must be
normalized into one common schema before merging.

### 2.3 Known messiness to expect (per brief)
- Duplicate records (exact and near-duplicate/fuzzy).
- Invalid values (negative amounts, out-of-range severities, empty required fields,
  impossible enum values).
- Inconsistent formats (date formats varying row to row, mixed casing in company names,
  whitespace, different currency/number formats).
- Broken dates (unparsable strings, future dates, epoch 0, swapped day/month).

## 3. Functional requirements

| # | Requirement | Notes |
|---|---|---|
| FR1 | Ingest from mock API with pagination handling | Retry/backoff on transient errors |
| FR2 | Ingest CSV | Handle encoding issues, header normalization |
| FR3 | Unify schema from both sources | One canonical internal schema |
| FR4 | Validate every record against explicit rules | Log/quarantine invalid rows, don't silently drop |
| FR5 | Normalize formats | Dates → ISO 8601; company names → canonical casing/trim; currency → numeric |
| FR6 | Deduplicate | Exact-match + near-duplicate strategy; documented tie-break rule for which record wins |
| FR7 | Process with PySpark | DataFrame transformations for cleaning/aggregation, not just final scoring |
| FR8 | Compute per-company risk score | Documented formula; deterministic; explainable per-company breakdown |
| FR9 | Persist final dataset | Parquet + CSV in `outputs/` |
| FR10 | Generate chart(s) | At minimum: risk-score distribution and/or top-N riskiest companies |
| FR11 | Serve REST API over final results | List/detail/filter/sort/paginate endpoints |
| FR12 | Automated tests | Unit tests for validators, dedup, scoring; integration test for API endpoints |
| FR13 | README | Setup, run instructions, architecture, and the 9 required brief points |

## 4. Non-functional requirements

- **Reproducibility**: same input → same output, every run (no unseeded randomness in
  dedup/scoring).
- **Explainability**: every dropped/quarantined row and every dedup decision should be
  traceable in logs or an artifact (e.g. `outputs/quarantine.csv`,
  `outputs/dedup_report.json`).
- **Runnability**: a reviewer with Python + Docker (or just Python + Java for Spark)
  should be able to run this in under ~10 minutes following the README.
- **Code quality**: typed where reasonable, small focused functions/modules, no
  monolithic scripts.

## 5. Risk score — design (placeholder formula, confirm against brief)

If the brief doesn't specify an exact formula, default to a transparent weighted model
per company, computed over that company's *cleaned, deduped* events:

```
risk_score = (
      w_freq   * normalized(event_count_last_N_months)
    + w_sev    * normalized(avg_severity_or_amount)
    + w_recency* recency_weight(most_recent_event_date)
    + w_variety* normalized(distinct_event_categories)
)
```

- Normalize each component to 0–1 (min-max or percentile rank across companies) before
  weighting, so the score is comparable across companies and stays in a fixed range
  (e.g. 0–100).
- Weights should live in one config location (`config/scoring.yaml`), not hardcoded
  inline, so they're easy to explain/tune and to cite in the README.
- Document the formula and weight choices explicitly in the README — the reviewer cares
  more about *justification* than the exact numbers.

## 6. Out of scope

- ML-based risk modeling (a documented deterministic formula is what's expected here).
- User auth on the API.
- Real-time/streaming ingestion — batch pipeline is sufficient.