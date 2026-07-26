# 06 — API Specification

> Framework: FastAPI. Base URL (local): `http://localhost:8000`. Auto docs at
> `/docs` (Swagger) and `/redoc`.

## 1. Data source for the API

The API loads `outputs/final_dataset.parquet` **once at startup** (via a FastAPI
`lifespan`/dependency), not on every request. If the file is missing, fail fast at
startup with a clear error telling the user to run `scripts/run_pipeline.sh` first.

## 2. Endpoints

### `GET /health`
Simple liveness check.

**200**
```json
{ "status": "ok" }
```

---

### `GET /companies`
List companies with their risk scores. Supports pagination, sorting, and basic
filtering.

**Query params**
| param | type | default | notes |
|---|---|---|---|
| `page` | int | 1 | 1-indexed |
| `page_size` | int | 20 | max 100 |
| `sort_by` | str | `risk_score` | one of `risk_score`, `event_count`, `company_name` |
| `order` | str | `desc` | `asc` or `desc` |
| `min_score` | float | none | filter: risk_score >= min_score |
| `max_score` | float | none | filter: risk_score <= max_score |
| `q` | str | none | case-insensitive substring match on company name |

**200**
```json
{
  "page": 1,
  "page_size": 20,
  "total": 143,
  "results": [
    {
      "company_id": "acme-corp",
      "company_name": "Acme Corp",
      "risk_score": 78.4,
      "event_count": 12,
      "last_event_date": "2026-05-11",
      "category_diversity": 4
    }
  ]
}
```

**400** — invalid query params (e.g. `page_size > 100`, unknown `sort_by`)
```json
{ "detail": "page_size must be between 1 and 100" }
```

---

### `GET /companies/{company_id}`
Full detail for one company, including the risk score breakdown.

**200**
```json
{
  "company_id": "acme-corp",
  "company_name": "Acme Corp",
  "risk_score": 78.4,
  "score_breakdown": {
    "frequency_component": 0.81,
    "severity_component": 0.65,
    "recency_component": 0.90,
    "diversity_component": 0.55,
    "weights_used": {
      "w_freq": 0.3, "w_sev": 0.3, "w_recency": 0.2, "w_variety": 0.2
    }
  },
  "event_count": 12,
  "last_event_date": "2026-05-11",
  "category_diversity": 4
}
```

**404**
```json
{ "detail": "Company 'acme-corp' not found" }
```

---

### `GET /companies/{company_id}/events`
The individual cleaned/deduped events that fed into that company's aggregate/score.
Useful for auditability.

**Query params**: `page`, `page_size` (same defaults as above)

**200**
```json
{
  "company_id": "acme-corp",
  "page": 1,
  "page_size": 20,
  "total": 12,
  "results": [
    {
      "event_id": "evt-00921",
      "event_type": "regulatory_fine",
      "event_date": "2026-05-11",
      "severity": 7.5,
      "source": "api"
    }
  ]
}
```

**404** — unknown company id, same shape as above.

---

### (Optional, if time allows) `GET /stats`
Aggregate stats across the whole dataset — mean/median score, total companies,
total events post-cleaning, count quarantined during ingestion. Useful for a quick
sanity dashboard and reused for the chart data.

## 3. Error handling conventions

- All errors return `{"detail": "<message>"}` (FastAPI's default shape) with correct
  HTTP status codes: `400` for bad input, `404` for missing resource, `500` only for
  truly unexpected server errors (should be rare/never in a demo app — treat any 500
  during testing as a bug to fix, not a case to test around).
- Validation of query params should happen via FastAPI/Pydantic types + `Query(...)`
  constraints, not manual `if` chains, wherever possible.

## 4. Pagination convention

- 1-indexed `page`.
- `total` is the total number of matching results *before* pagination is applied.
- Response always includes `page`, `page_size`, `total`, `results` — consistent shape
  across all list endpoints.

## 5. Non-functional

- Response times should be near-instant since data is preloaded in memory
  (pandas/dict lookup) — no per-request Spark or disk I/O beyond startup.
- CORS: enable permissive CORS for local dev (`allow_origins=["*"]`) since this is a
  take-home demo, not production.