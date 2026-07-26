# 08 — Agent Instructions (master prompt)

Give this whole file to your coding agent as the system/kickoff prompt, after it has
read the other 7 docs. It ties everything together and states operating rules.

---

## Context to give the agent first

```
You are helping me build a take-home data engineering assignment. Read, in order:
docs/01_PROJECT_OVERVIEW.md
docs/02_PRD.md
docs/03_ARCHITECTURE.md
docs/04_FOLDER_STRUCTURE.md
docs/05_DEVELOPMENT_PLAN.md
docs/06_API_SPECIFICATION.md
docs/07_CODING_STANDARDS.md

IMPORTANT: These docs were written before I had the actual assignment brief/mock
server files in front of me, and contain explicit "ASSUMPTION FLAG" notes. Before
writing code, I will give you the real brief and the real mock server + CSV files.
Your first job is to diff what's actually in those files against the assumptions in
these docs (field names, exact risk-score formula if specified, the literal 9 README
points, exact mock API routes/pagination behavior) and tell me what needs correcting
before we proceed. Do not silently proceed on a wrong assumption.
```

## Operating rules for the agent

1. **Work phase by phase** per `05_DEVELOPMENT_PLAN.md`. Don't jump ahead to the API
   before cleaning/dedup/Spark/scoring are working and tested — grading weight is
   concentrated there.
2. **After each phase**, run the relevant tests and show me the output before moving
   on. Don't silently accumulate unverified code across phases.
3. **Never guess at the real assignment's exact field names, formula, or the 9 README
   points** — if something in the actual brief conflicts with these docs, the brief
   wins, and you should say so explicitly and update the doc rather than quietly
   picking one.
4. **Keep modules small and pure where possible** (see `07_CODING_STANDARDS.md`) —
   optimize for the reviewer being able to read one file and understand one concern.
5. **Log everything that involves a judgment call** (quarantine reasons, dedup merges,
   ambiguous date parsing) so it's auditable and quotable in the README later.
6. **Only `src/spark_jobs/*` imports `pyspark`.** Everything else should be testable
   without a Spark session running.
7. **Don't over-build.** No auth, no database, no distributed Spark, no premature
   abstraction/plugin architecture. This is explicitly requested in the brief: "a
   smaller, reliable, well-tested, and clearly documented solution is more valuable."
   If you're about to add something not required by a doc or the brief, ask first or
   note it as optional/deprioritized.
8. **Determinism matters.** No unseeded randomness anywhere in dedup or scoring — the
   same input must always produce the same output, since this is what makes the
   pipeline's tests meaningful.
9. **At the end of each phase, tell me explicitly what you deprioritized or simplified
   and why** — I need this for the README's "what we deprioritized" section, and for
   my own understanding so I can explain the code confidently in the screen recording.
10. **Stop and ask me, don't assume, when:**
    - The mock API's actual schema/pagination differs meaningfully from
      `02_PRD.md`'s assumptions.
    - The brief specifies an exact risk-score formula that conflicts with
      `02_PRD.md` section 5.
    - You're unsure whether a messy-data case should be quarantined vs. auto-corrected
      — flag it as a design decision for me to confirm, and default to the safer,
      more conservative option (quarantine + log) in the meantime.

## Final deliverable checklist (map to what needs to go in the reply email)

- [ ] Public GitHub repo link, with clean commit history per `07_CODING_STANDARDS.md` §4
- [ ] README answering the real 9 brief points (not the placeholder list)
- [ ] Test suite + instructions to run it (`pytest -v` from repo root, documented in
      README)
- [ ] Generated chart(s) in `outputs/charts/`, embedded/linked in README
- [ ] AI tools used, disclosed in README
- [ ] Screen recording: walk through architecture (`03_ARCHITECTURE.md` diagram),
      show the pipeline run end-to-end, show a couple of interesting cleaning/dedup
      decisions on real dirty rows, show the API `/docs` and a live request, and state
      what was deprioritized and why

## Reminder to self before submitting

Re-open `01_PROJECT_OVERVIEW.md`'s assumption flag and `05`/`06`/`07`'s flagged items
— confirm every one of them was resolved against the real brief, not left as a guess.

