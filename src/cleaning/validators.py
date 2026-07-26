"""
SignalWatch — Record validation and cleaning pipeline.

Applies normalizers and validation rules to each record, producing
two outputs: clean records and quarantined records with reasons.

Design decisions:
- A record is quarantined if ANY required field fails validation.
- We never silently drop — every quarantine has a logged reason.
- Ambiguous but parseable data is normalized, not quarantined.
- One bad field does NOT infect other fields — we normalize what we can.
"""

import csv
import os
from typing import Any, Dict, List, Optional, Tuple

from src.cleaning.normalizers import (
    coerce_confidence,
    coerce_severity,
    normalize_category,
    normalize_company_name,
    normalize_country,
    normalize_description,
    parse_date,
    validate_date_range,
)
from src.cleaning.schema import REQUIRED_FIELDS
from src.utils.config import get_setting, project_root
from src.utils.logger import get_logger

logger = get_logger(__name__)


def validate_record(record: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate a single record against all rules.

    Args:
        record: A raw event dict.

    Returns:
        (is_valid, list_of_reasons) — reasons is empty if valid.
    """
    reasons: List[str] = []

    # --- Required field: company_name ---
    company_name = record.get("company_name")
    if company_name is None or (isinstance(company_name, str) and not company_name.strip()):
        reasons.append("missing or blank company_name")

    # --- Required field: category ---
    category = record.get("category")
    if category is None or (isinstance(category, str) and not category.strip()):
        reasons.append("missing category")
    else:
        _, cat_err = normalize_category(category)
        if cat_err:
            reasons.append(cat_err)

    # --- Required field: severity ---
    severity_raw = record.get("severity")
    _, sev_err = coerce_severity(severity_raw)
    if sev_err:
        reasons.append(sev_err)

    # --- Required field: confidence ---
    confidence_raw = record.get("confidence")
    _, conf_err = coerce_confidence(confidence_raw)
    if conf_err:
        reasons.append(conf_err)

    # --- Required field: published_at ---
    published_at = record.get("published_at")
    parsed_dt, date_err = parse_date(published_at)
    if date_err:
        reasons.append(date_err)
    elif parsed_dt is not None:
        range_err = validate_date_range(parsed_dt)
        if range_err:
            reasons.append(range_err)

    return len(reasons) == 0, reasons


def clean_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """
    Apply all normalizations to a validated record.

    This should only be called on records that passed validation.

    Args:
        record: A raw event dict that has been validated.

    Returns:
        Enriched event dict with normalized/cleaned fields added.
    """
    cleaned = dict(record)  # shallow copy

    # Company name
    normalized_name, original_name = normalize_company_name(record.get("company_name"))
    cleaned["company_name_original"] = original_name
    cleaned["company_name_normalized"] = normalized_name

    # Category
    category_norm, _ = normalize_category(record.get("category"))
    cleaned["category_normalized"] = category_norm

    # Date
    parsed_dt, _ = parse_date(record.get("published_at"))
    cleaned["published_at_parsed"] = parsed_dt

    # Severity
    severity_clean, _ = coerce_severity(record.get("severity"))
    cleaned["severity_clean"] = severity_clean

    # Confidence
    confidence_clean, _ = coerce_confidence(record.get("confidence"))
    cleaned["confidence_clean"] = confidence_clean

    # Country
    cleaned["country_normalized"] = normalize_country(record.get("country"))

    # Description
    cleaned["description_normalized"] = normalize_description(record.get("description"))

    # Reporting source — for API records the original `source` key holds reporting_source
    if "reporting_source" not in cleaned:
        cleaned["reporting_source"] = record.get("source") if record.get("source") not in ("api", "csv") else None

    return cleaned


def clean_and_validate(
    records: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Run validation and cleaning on all records.

    Args:
        records: List of raw event dicts from ingestion.

    Returns:
        (clean_records, quarantined_records) — quarantined records have
        a `_quarantine_reasons` field listing why they were rejected.
    """
    clean: List[Dict[str, Any]] = []
    quarantined: List[Dict[str, Any]] = []

    logger.info("Starting validation on %d records", len(records))

    for i, record in enumerate(records):
        is_valid, reasons = validate_record(record)

        if is_valid:
            cleaned = clean_record(record)
            clean.append(cleaned)
        else:
            record["_quarantine_reasons"] = reasons
            quarantined.append(record)
            logger.info(
                "  QUARANTINE [%s] %s: %s",
                record.get("event_id", f"row-{i}"),
                record.get("company_name", "<blank>"),
                "; ".join(reasons),
            )

    logger.info(
        "Validation complete: %d valid, %d quarantined (of %d total)",
        len(clean), len(quarantined), len(records),
    )
    return clean, quarantined


def write_quarantine_csv(
    quarantined: List[Dict[str, Any]],
    output_path: Optional[str] = None,
) -> str:
    """
    Write quarantined records to a CSV file with reasons.

    Args:
        quarantined: List of quarantined record dicts.
        output_path: Override output path (default: from config).

    Returns:
        Path to the written file.
    """
    if output_path is None:
        output_path = os.path.join(
            project_root(),
            get_setting("outputs", "quarantine_csv", default="outputs/quarantine.csv"),
        )

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    fieldnames = [
        "event_id", "company_name", "category", "severity", "confidence",
        "published_at", "country", "source", "description", "quarantine_reasons",
    ]

    with open(output_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()

        for record in quarantined:
            row = {
                "event_id": record.get("event_id", ""),
                "company_name": record.get("company_name", ""),
                "category": record.get("category", ""),
                "severity": record.get("severity", ""),
                "confidence": record.get("confidence", ""),
                "published_at": record.get("published_at", ""),
                "country": record.get("country", ""),
                "source": record.get("source", ""),
                "description": record.get("description", ""),
                "quarantine_reasons": "; ".join(record.get("_quarantine_reasons", [])),
            }
            writer.writerow(row)

    logger.info("Wrote %d quarantined records to %s", len(quarantined), output_path)
    return output_path
