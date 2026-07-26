# 01 — Project Overview

> ⚠️ ASSUMPTION FLAG: The actual assignment PDF/brief and mock-server files were not
> available when this doc was written. Everything below is inferred from the task
> description ("public-event records from an API and a CSV, clean/validate, dedupe,
> process with PySpark, calculate a risk score per company, expose via REST API").
> Re-read this against the real brief before treating it as ground truth, and correct
> anything that conflicts with the actual PDF (esp. field names, risk-score formula,
> and the nine README points).

## 1. What we're building

A small data pipeline + API service that:

1. **Ingests** public-event records from two sources:
   - A local **mock REST API** (started with one command, e.g. `python mock_server/server.py`)
   - A **CSV file** shipped with the assignment
2. **Cleans & validates** the combined dataset (bad dates, invalid values, inconsistent
   formats/casing, missing required fields).
3. **Deduplicates** records that represent the same underlying event/company but differ
   in formatting, source, or minor field noise.
4. **Processes** the cleaned, deduped data with **PySpark** (this is a required tool, not
   optional — even if the dataset is small, the brief calls it out explicitly, so the
   pipeline must demonstrably run through Spark DataFrames/transformations, not just
   pandas).
5. **Computes a risk score per company** from the event history (frequency, severity,
   recency, category mix — see `14... RISK SCORING` — actually consolidated into this
   doc's later sections since we're only doing 8 files this round).
6. **Exposes results via a REST API** (FastAPI recommended) with at least: list
   companies + scores, get one company's detail/events, and some
   filter/sort/pagination.
7. Produces a **chart/visualization** of the results (e.g. risk-score distribution,
   top-N riskiest companies, events-over-time) as a deliverable artifact.
8. Ships with **tests**, a **README** answering the assignment's 9 required points, and
   is runnable end-to-end with a small number of documented commands.

## 2. Why each piece exists (rationale, for the agent to reason from)

- **Two ingestion sources (API + CSV)** exist to test that we can normalize schema drift
  between sources before doing anything else — this is the first real "messy data"
  challenge.
- **Cleaning/validation** is graded on judgment: which rows are salvageable vs. must be
  dropped/quarantined, and whether decisions are logged and explainable.
- **Deduplication** is graded on strategy: exact-match dedup is trivial and insufficient;
  we need a documented near-duplicate strategy (e.g. normalized company name + event
  type + date window) with a clear tie-break rule for which duplicate survives.
- **PySpark** is graded on correct, idiomatic use (DataFrame API, avoiding row-by-row
  Python loops/UDF overuse, sensible partitioning) — not on scale, since the dataset is
  small. Treat it as "show you can use Spark correctly," not "make it big-data fast."
- **Risk score** is graded on: a defensible, documented formula; deterministic and
  explainable output; sensitivity to the kind of dirty data in the set (i.e., cleaning
  bugs should visibly break the score, so the score is a good regression check for the
  rest of the pipeline).
- **REST API** is graded on: clean route design, input validation, error handling,
  and (ideally) auto-generated docs (FastAPI's `/docs`).
- **Tests** are graded on: coverage of the *interesting* logic (validators, dedup,
  scoring) rather than trivial coverage of getters/setters.
- **README's 9 points** — the actual brief lists 9 specific points to address. Since we
  don't have the literal list, `07_CODING_STANDARDS.md`'s appendix and
  `08_AGENT_INSTRUCTIONS.md` both flag "confirm the 9 points against the brief and slot
  them into the README" as an explicit TODO. Do not invent and finalize 9 points without
  cross-checking the source PDF.

## 3. Definition of done

- `docker-compose up` or a documented 3–5 command sequence takes a fresh clone from zero
  to: mock API running, pipeline executed, API serving results, tests passing.
- Final dataset (cleaned + deduped + scored) is persisted (Parquet and/or CSV) in
  `outputs/`.
- At least one chart image is generated into `outputs/charts/`.
- `pytest` passes with meaningful coverage on cleaning, dedup, and scoring modules.
- README explicitly answers the 9 brief points, documents deprioritized optional
  features and why, and lists AI tools used.

## 4. Explicit non-goals (unless the real brief says otherwise)

- No need for a persistent database (files/Parquet are enough) unless the brief asks
  for one.
- No need for authentication/authorization on the REST API unless specified.
- No need for distributed/cluster Spark — local mode is fine and expected.
- No need to handle datasets larger than what's provided — don't over-engineer for
  "big data" scale that isn't being tested.