"""
SignalWatch — Pipeline runner (orchestrator).

Single entry point that wires all pipeline phases together:
    Ingest → Clean/Validate → Deduplicate → Spark Aggregate → Score → Persist → Charts

Usage:
    python -m src.pipeline_runner

Logs row counts at every stage so a reviewer can trace data loss.
"""

import json
import os
import sys
import time
from typing import Any, Dict, List

import pandas as pd

from src.cleaning.validators import clean_and_validate, write_quarantine_csv
from src.dedup.deduplicator import deduplicate, write_dedup_report
from src.ingestion.api_client import fetch_all_events, APIClientError
from src.ingestion.csv_loader import load_csv_events
from src.reporting.charts import generate_all_charts
from src.scoring.risk_score import compute_risk_scores
from src.spark_jobs.pipeline import run_spark_pipeline
from src.utils.config import get_setting, project_root
from src.utils.logger import get_logger

logger = get_logger(__name__)


def run_pipeline(use_mock_api: bool = True) -> Dict[str, Any]:
    """
    Execute the full SignalWatch data pipeline.

    Args:
        use_mock_api: If True, fetch from the mock API. If False, read
            events_api.json directly (fallback).

    Returns:
        Summary dict with counts at each stage.
    """
    start_time = time.time()
    summary: Dict[str, Any] = {}

    logger.info("=" * 60)
    logger.info("SignalWatch Pipeline — Starting")
    logger.info("=" * 60)

    # === Stage 1: Ingestion ===
    logger.info("\n--- Stage 1: Ingestion ---")

    api_records = _ingest_api(use_mock_api)
    csv_records = load_csv_events()

    all_records = api_records + csv_records
    summary["api_records"] = len(api_records)
    summary["csv_records"] = len(csv_records)
    summary["total_raw"] = len(all_records)

    logger.info(
        "Ingestion totals: API=%d, CSV=%d, Total=%d",
        len(api_records), len(csv_records), len(all_records),
    )

    # === Stage 2: Cleaning & Validation ===
    logger.info("\n--- Stage 2: Cleaning & Validation ---")

    clean_records, quarantined = clean_and_validate(all_records)
    write_quarantine_csv(quarantined)

    summary["valid_records"] = len(clean_records)
    summary["rejected_records"] = len(quarantined)

    logger.info(
        "Cleaning results: %d valid, %d quarantined",
        len(clean_records), len(quarantined),
    )

    # === Stage 3: Deduplication ===
    logger.info("\n--- Stage 3: Deduplication ---")

    deduped_records, dedup_report = deduplicate(clean_records)
    write_dedup_report(dedup_report)

    duplicates_removed = len(clean_records) - len(deduped_records)
    summary["deduped_records"] = len(deduped_records)
    summary["duplicates_removed"] = duplicates_removed

    logger.info(
        "Dedup results: %d records → %d survivors (%d duplicates removed)",
        len(clean_records), len(deduped_records), duplicates_removed,
    )

    # === Stage 4: PySpark Aggregation ===
    logger.info("\n--- Stage 4: PySpark Aggregation ---")

    company_df = run_spark_pipeline(deduped_records)
    summary["companies_processed"] = len(company_df)

    logger.info("Spark aggregation: %d companies", len(company_df))

    # === Stage 5: Risk Scoring ===
    logger.info("\n--- Stage 5: Risk Scoring ---")

    scored_df = compute_risk_scores(company_df)

    logger.info(
        "Scoring complete: scores range %.1f – %.1f",
        scored_df["risk_score"].min(), scored_df["risk_score"].max(),
    )

    # === Stage 6: Persistence ===
    logger.info("\n--- Stage 6: Persistence ---")

    _persist_final_dataset(scored_df, deduped_records)

    # === Stage 7: Charts ===
    logger.info("\n--- Stage 7: Charts ---")

    chart_paths = generate_all_charts(scored_df)
    summary["charts_generated"] = len(chart_paths)

    # === Summary ===
    elapsed = time.time() - start_time
    summary["elapsed_seconds"] = round(elapsed, 1)

    logger.info("\n" + "=" * 60)
    logger.info("Pipeline completed in %.1f seconds", elapsed)
    logger.info("Summary:")
    for key, value in summary.items():
        logger.info("  %-25s %s", key, value)
    logger.info("=" * 60)

    return summary


def _ingest_api(use_mock_api: bool) -> List[Dict[str, Any]]:
    """Ingest from mock API or fallback to JSON file."""
    if use_mock_api:
        try:
            return fetch_all_events()
        except APIClientError as exc:
            logger.warning(
                "Mock API unavailable (%s). Falling back to events_api.json.",
                exc,
            )

    # Fallback: load from JSON file directly
    json_path = os.path.join(
        project_root(),
        get_setting("data", "events_api_json", default="events_api.json"),
    )
    logger.info("Loading API data from JSON file: %s", json_path)

    with open(json_path, "r", encoding="utf-8") as fh:
        records = json.load(fh)

    # Add source and reporting_source fields
    for record in records:
        record["reporting_source"] = record.pop("source", None)
        record["source"] = "api"

    logger.info("Loaded %d records from %s", len(records), json_path)
    return records


def _persist_final_dataset(
    scored_df: pd.DataFrame,
    deduped_records: List[Dict[str, Any]],
) -> None:
    """Write final dataset to parquet and CSV."""
    root = project_root()

    parquet_path = os.path.join(
        root, get_setting("outputs", "final_parquet", default="outputs/final_dataset.parquet"),
    )
    csv_path = os.path.join(
        root, get_setting("outputs", "final_csv", default="outputs/final_dataset.csv"),
    )
    os.makedirs(os.path.dirname(parquet_path), exist_ok=True)

    # Prepare a clean DataFrame for output — drop internal columns and convert
    # complex types to serializable formats
    output_df = scored_df.copy()

    # Convert list columns to JSON strings for parquet/CSV compatibility
    if "event_categories" in output_df.columns:
        output_df["event_categories"] = output_df["event_categories"].apply(
            lambda x: json.dumps(x) if isinstance(x, list) else str(x)
        )
    if "weights_used" in output_df.columns:
        output_df["weights_used"] = output_df["weights_used"].apply(
            lambda x: json.dumps(x) if isinstance(x, dict) else str(x)
        )

    output_df.to_parquet(parquet_path, index=False)
    logger.info("  Wrote %s (%d rows)", parquet_path, len(output_df))

    output_df.to_csv(csv_path, index=False)
    logger.info("  Wrote %s (%d rows)", csv_path, len(output_df))

    # Also save the event-level data for the API's /companies/{id}/events endpoint
    events_path = os.path.join(root, "outputs", "events_clean.parquet")
    events_df = pd.DataFrame(_extract_event_fields(deduped_records))
    events_df.to_parquet(events_path, index=False)
    logger.info("  Wrote %s (%d rows)", events_path, len(events_df))


def _extract_event_fields(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract the fields needed for the /companies/{id}/events API endpoint."""
    return [
        {
            "event_id": r.get("event_id"),
            "company_name_normalized": r.get("company_name_normalized"),
            "category_normalized": r.get("category_normalized"),
            "published_at_parsed": r.get("published_at_parsed"),
            "severity_clean": r.get("severity_clean"),
            "confidence_clean": r.get("confidence_clean"),
            "source": r.get("source"),
            "country_normalized": r.get("country_normalized"),
            "reporting_source": r.get("reporting_source"),
            "description": r.get("description"),
        }
        for r in records
    ]


if __name__ == "__main__":
    # Allow running with --no-api flag to skip mock API
    use_api = "--no-api" not in sys.argv
    summary = run_pipeline(use_mock_api=use_api)
    print(json.dumps(summary, indent=2))
