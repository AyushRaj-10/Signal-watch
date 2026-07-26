"""
SignalWatch — CSV file loader.

Loads event records from the raw CSV file and maps them to the same
canonical raw schema used by the API client.
"""

import csv
import os
from typing import Any, Dict, List, Optional

from src.utils.config import get_setting, project_root
from src.utils.logger import get_logger

logger = get_logger(__name__)


def load_csv_events(filepath: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Load event records from the raw CSV file.

    The CSV uses the same 9 field names as the API:
        event_id, company_name, category, severity, confidence,
        published_at, country, source, description

    Args:
        filepath: Path to the CSV file. Default: from config (data/raw/events.csv).

    Returns:
        List of raw event dicts with `source` field set to "csv"
        (overwriting any existing source value from the CSV column,
        which represents the reporting source — we store that separately
        as `reporting_source`).
    """
    if filepath is None:
        filepath = os.path.join(
            project_root(),
            get_setting("data", "raw_csv", default="data/raw/events.csv"),
        )

    if not os.path.exists(filepath):
        raise FileNotFoundError(
            f"CSV file not found at {filepath}. "
            "Ensure events.csv is placed in data/raw/."
        )

    records: List[Dict[str, Any]] = []

    with open(filepath, "r", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)

        if reader.fieldnames is None:
            raise ValueError(f"CSV file at {filepath} has no header row")

        # Strip whitespace from header names
        reader.fieldnames = [f.strip() for f in reader.fieldnames]

        logger.info("Loading CSV from %s (fields: %s)", filepath, reader.fieldnames)

        for row_num, row in enumerate(reader, start=2):  # row 1 is header
            record = _normalize_row(row, row_num)
            records.append(record)

    logger.info("CSV ingestion complete: %d records loaded", len(records))
    return records


def _normalize_row(row: Dict[str, str], row_num: int) -> Dict[str, Any]:
    """
    Map a CSV row to the canonical raw schema.

    The CSV `source` column contains the reporting source (e.g. "Market Signals Digest").
    We preserve that as `reporting_source` and set `source` to "csv" for data lineage.
    """
    return {
        "event_id": _clean_value(row.get("event_id")),
        "company_name": _clean_value(row.get("company_name")),
        "category": _clean_value(row.get("category")),
        "severity": _clean_value(row.get("severity")),
        "confidence": _clean_value(row.get("confidence")),
        "published_at": _clean_value(row.get("published_at")),
        "country": _clean_value(row.get("country")),
        "reporting_source": _clean_value(row.get("source")),
        "description": _clean_value(row.get("description")),
        "source": "csv",
        "_csv_row_num": row_num,
    }


def _clean_value(value: Optional[str]) -> Optional[str]:
    """Return None for empty/whitespace-only strings, otherwise strip whitespace."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None
