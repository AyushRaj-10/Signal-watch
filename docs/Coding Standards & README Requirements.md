# 07 — Coding Standards & README Requirements

## 1. General style

- Python 3.11+, PEP8, type hints on function signatures (at minimum on all public
  functions in `src/`).
- Small, single-purpose functions/modules — no 300-line scripts. If a function needs a
  comment to explain "what" it's doing (not "why"), it probably needs to be split.
- No hardcoded magic numbers/paths in logic files — pull from `config/*.yaml` via
  `src/utils/config.py`.
- Prefer pure functions for cleaning/dedup/scoring logic (input → output, no hidden
  state) so they're trivially unit-testable.
- Docstrings on every public function: one-line summary + args/returns. Not required on
  trivial private helpers.
- Logging via `src/utils/logger.py` (standard `logging` module, not bare `print`) for
  anything in the pipeline — record counts at each stage, quarantine reasons, dedup
  decisions. `print` is fine only in throwaway exploration scripts.

## 2. Spark-specific standards

- Only `src/spark_jobs/*` may `import pyspark`.
- Always define an explicit `StructType` schema when creating DataFrames from Python
  data — never rely on `inferSchema` for correctness-critical data.
- Avoid Python UDFs where a native Spark SQL function will do (native functions are
  faster and are what's being graded on "idiomatic Spark use").
- Set `spark.sparkContext.setLogLevel("WARN")` so pipeline output isn't drowned by
  Spark's own logging.

## 3. Testing standards

- `pytest`, one test file per module under test, named `test_<module>.py`.
- Unit tests (validators, normalizers, dedup, scoring) should not require a Spark
  session or network access — pure in-memory fixtures.
- Integration tests (Spark pipeline, API) can be slower and are allowed to spin up
  real Spark/TestClient instances.
- Every "gotcha" rule from the brief (bad dates, dupes, invalid values, inconsistent
  formats) should have at least one dedicated test asserting it's handled correctly —
  these are the tests a reviewer will look for first.
- Aim for tests that assert *behavior*, not implementation details (e.g. assert the
  cleaned record's date is `"2026-05-11"`, not that some private helper was called).

## 4. Git workflow

- Commit in small, logical chunks that roughly track the phases in
  `05_DEVELOPMENT_PLAN.md` (e.g. "ingestion", "cleaning+validation",
  "dedup", "spark pipeline", "risk scoring", "api", "tests+readme") — this gives the
  reviewer a readable history of your reasoning, which the brief explicitly says it
  cares about.
- Write commit messages that state *what* and *why*, not just "wip" / "fix".
- `.gitignore`: `outputs/` (except maybe one example chart), `__pycache__`, `.venv`,
  Spark's `derby.log`/`metastore_db` if local Hive metastore files show up.

## 5. README requirements

> ⚠️ The assignment brief specifies **9 required points** the README must address.
> The literal list wasn't available when this doc was written — **paste the real 9
> points from the brief here before writing the README**, then answer each one
> explicitly (numbered, so the reviewer can check them off). Do not submit a README
> that only vaguely gestures at these.

Regardless of the exact 9 points, the README should at minimum include:

1. **Setup instructions** — exact commands from a clean clone to a running system
   (env creation, `pip install -r requirements.txt`, starting the mock server,
   running the pipeline, starting the API).
2. **Architecture overview** — short version of `03_ARCHITECTURE.md`'s diagram plus a
   sentence per layer.
3. **Data cleaning & validation decisions** — what rules were applied, what was
   quarantined and why, with 1–2 concrete before/after examples pulled from the real
   data.
4. **Deduplication strategy** — the exact rule used, why, and a concrete example of two
   records that were merged.
5. **Risk score formula** — the formula, the meaning of each component, and how weights
   were chosen (even if "chosen by judgment, tune via config/scoring.yaml" — that's a
   legitimate answer if stated clearly).
6. **API documentation** — endpoint list (or "see `/docs`"), example request/response.
7. **Testing** — how to run tests, what's covered, what isn't and why.
8. **What was deprioritized and why** — explicit, per the brief's instruction that a
   smaller reliable solution beats a larger fragile one.
9. **AI tools used** — which tools, roughly how (e.g. "used for boilerplate FastAPI
   routes and test scaffolding; all cleaning/dedup/scoring logic reviewed and adjusted
   by hand").
10. **The chart(s)** — embed or link the generated image(s) from `outputs/charts/`.

Keep the README itself concise — link out to `docs/` for deep detail rather than
duplicating it wholesale.

## 6. Error handling philosophy (applies pipeline-wide)

- Never let one bad row crash the whole pipeline — validate defensively, quarantine,
  continue.
- Never silently coerce ambiguous data without logging it (e.g. if a date is
  ambiguous like `01/02/2026`, pick a rule — e.g. assume ISO-like `MM/DD` — document
  it, and log how many records hit that ambiguous path).
- Fail loudly and early for structural/config problems (missing files, bad config,
  unreachable mock API) rather than producing a silently-empty output.