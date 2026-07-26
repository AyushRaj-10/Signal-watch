# 04 — Folder Structure

```
project-root/
│
├── docs/                              # planning docs (this set of 8 files)
│   ├── 01_PROJECT_OVERVIEW.md
│   ├── 02_PRD.md
│   ├── 03_ARCHITECTURE.md
│   ├── 04_FOLDER_STRUCTURE.md
│   ├── 05_DEVELOPMENT_PLAN.md
│   ├── 06_API_SPECIFICATION.md
│   ├── 07_CODING_STANDARDS.md
│   └── 08_AGENT_INSTRUCTIONS.md
│
├── mock_server/                       # provided mock API (copy of assignment files)
│   └── ...                            # do not modify unless required
│
├── data/
│   ├── raw/                           # original CSV(s) as provided, untouched
│   │   └── events.csv
│   └── external/                      # anything else provided (schemas, sample JSON)
│
├── src/
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── api_client.py              # fetch + paginate mock API
│   │   └── csv_loader.py              # load + map CSV to unified raw schema
│   │
│   ├── cleaning/
│   │   ├── __init__.py
│   │   ├── schema.py                  # canonical record schema (pydantic model)
│   │   ├── validators.py              # row-level validation rules
│   │   └── normalizers.py             # date/string/number normalization
│   │
│   ├── dedup/
│   │   ├── __init__.py
│   │   └── deduplicator.py            # exact + near-duplicate dedup, survivorship rule
│   │
│   ├── spark_jobs/
│   │   ├── __init__.py
│   │   ├── spark_session.py           # SparkSession factory/config
│   │   └── pipeline.py                # Spark DataFrame transforms + aggregations
│   │
│   ├── scoring/
│   │   ├── __init__.py
│   │   └── risk_score.py              # per-company risk score calculation
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── main.py                    # FastAPI app entrypoint
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   └── companies.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── company.py             # Pydantic response models
│   │   └── dependencies.py            # e.g. loading persisted dataset once at startup
│   │
│   ├── pipeline_runner.py             # orchestrates ingestion→clean→dedup→spark→score→persist
│   │
│   └── utils/
│       ├── __init__.py
│       ├── logger.py
│       └── config.py                  # loads YAML config
│
├── config/
│   ├── settings.yaml                  # paths, API base URL, ports
│   └── scoring.yaml                   # risk score weights, thresholds
│
├── tests/
│   ├── unit/
│   │   ├── test_validators.py
│   │   ├── test_normalizers.py
│   │   ├── test_dedup.py
│   │   └── test_risk_score.py
│   ├── integration/
│   │   ├── test_pipeline_end_to_end.py
│   │   └── test_api.py
│   └── fixtures/
│       ├── sample_api_records.json
│       └── sample_csv_rows.csv
│
├── notebooks/                         # optional exploration; not required for grading
│   └── exploration.ipynb
│
├── outputs/
│   ├── final_dataset.parquet
│   ├── final_dataset.csv
│   ├── quarantine.csv                 # rows dropped, with reason
│   ├── dedup_report.json              # what was merged/dropped and why
│   └── charts/
│       └── risk_score_distribution.png
│
├── scripts/
│   ├── run_pipeline.sh                # single command: run whole pipeline
│   └── run_api.sh                     # single command: start API server
│
├── requirements.txt
├── Makefile                           # optional: make setup / make run / make test
├── docker-compose.yml                 # optional
├── .env.example
├── .gitignore
└── README.md                          # answers the 9 brief points + run instructions
```

## Notes for the agent

- Keep `src/spark_jobs/` the *only* place importing `pyspark` so unit tests for
  cleaning/dedup/scoring don't pay the Spark startup cost.
- `outputs/` should be in `.gitignore` except maybe a checked-in example chart for the
  README — regenerate everything else via the pipeline script.
- `tests/fixtures/` should contain small, hand-crafted dirty-data examples that exercise
  every validation/normalization/dedup rule at least once — these are more valuable for
  grading than fixtures copied straight from the real dataset.