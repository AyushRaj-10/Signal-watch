"""
SignalWatch — Data normalizers.

Pure functions that transform raw field values into a canonical form.
Each normalizer preserves the original value for audit and returns the
cleaned value (or None if the value is unrecoverably invalid).
"""

import re
from datetime import datetime, date
from typing import Optional, Tuple

from dateutil import parser as dateutil_parser

from src.cleaning.schema import CATEGORY_MAPPING, COUNTRY_MAPPING
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Regex for common company name suffixes to strip during normalization
_SUFFIX_PATTERN = re.compile(
    r"\s*,?\s*\b(ltd\.?|pvt\.?\s*ltd\.?|inc\.?|corp\.?|llc\.?|plc\.?)\s*$",
    re.IGNORECASE,
)

# Pre-compiled patterns for date formats that dateutil struggles with
_DD_MM_YYYY = re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})$")
_YYYY_MM_DD_SLASH = re.compile(r"^(\d{4})/(\d{2})/(\d{2})")


def parse_date(value: Optional[str]) -> Tuple[Optional[datetime], Optional[str]]:
    """
    Parse a date string in any of the 6+ known formats into a datetime.

    Known formats (from DATA_DICTIONARY.md):
        2026-07-20T10:30:00Z      ISO 8601 with Z
        2026-07-20 10:30:00       space separated
        2026/07/20 10:30          slash separated
        20-07-2026                day-month-year
        July 3, 2026              long month name
        03 Jul 2026               short month name

    Args:
        value: Raw date string.

    Returns:
        (parsed_datetime, error_reason) — one will be None.
    """
    if value is None or not str(value).strip():
        return None, "empty date value"

    value = str(value).strip()

    # Quick reject for obviously invalid values
    if value.lower() in ("not-a-date", "null", "none", "n/a", "na", ""):
        return None, f"unparseable date: '{value}'"

    try:
        # Try DD-MM-YYYY pattern first (dateutil defaults to MM-DD which is wrong here)
        dd_mm = _DD_MM_YYYY.match(value)
        if dd_mm:
            day, month, year = int(dd_mm.group(1)), int(dd_mm.group(2)), int(dd_mm.group(3))
            parsed = datetime(year, month, day)
        else:
            # dateutil handles most other formats well
            parsed = dateutil_parser.parse(value, fuzzy=False)

        return parsed, None

    except (ValueError, OverflowError) as exc:
        return None, f"unparseable date: '{value}' ({exc})"


def validate_date_range(
    dt: datetime,
    min_year: int = 1990,
    max_future_days: int = 7,
) -> Optional[str]:
    """
    Check if a parsed date is within a sane range.

    Returns:
        Error reason string if invalid, None if valid.
    """
    from datetime import timedelta

    # Make both naive for comparison (all data is UTC)
    dt_naive = dt.replace(tzinfo=None) if dt.tzinfo is not None else dt
    now = datetime.now()

    if dt_naive.year < min_year:
        return f"date too old: year {dt_naive.year} < {min_year}"

    if dt_naive > now + timedelta(days=max_future_days):
        return f"date in the future: {dt_naive.date()} > {now.date()} + {max_future_days} days"

    return None


def normalize_company_name(value: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """
    Normalize a company name for matching/dedup.

    Steps:
        1. Strip leading/trailing whitespace
        2. Collapse internal multiple spaces
        3. Title-case
        4. Strip common suffixes (Ltd., Pvt Ltd, Inc., etc.)
        5. Strip trailing punctuation (commas, periods)

    Args:
        value: Raw company name.

    Returns:
        (normalized_name, original_name) — normalized is None if input is empty/None.
    """
    if value is None:
        return None, None

    original = value
    # Strip and collapse whitespace
    cleaned = " ".join(value.split())

    if not cleaned:
        return None, original

    # Title-case
    cleaned = cleaned.title()

    # Strip suffixes like "Ltd.", "Pvt Ltd"
    cleaned = _SUFFIX_PATTERN.sub("", cleaned).strip()

    # Strip trailing commas and periods
    cleaned = cleaned.rstrip(",. ")

    return cleaned, original


def normalize_category(value: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """
    Map a category variant to one of the 6 canonical category names.

    Args:
        value: Raw category string.

    Returns:
        (canonical_category, error_reason) — error_reason is set if unmappable.
    """
    if value is None or not str(value).strip():
        return None, "empty category"

    raw = str(value).strip().lower().replace("_", " ").replace("-", " ")
    # Collapse multiple spaces
    raw = " ".join(raw.split())

    # Direct lookup in our mapping (which already has normalized keys)
    # Try the raw value directly
    lookup = str(value).strip().lower()
    if lookup in CATEGORY_MAPPING:
        return CATEGORY_MAPPING[lookup], None

    # Try with underscores replaced by spaces
    lookup_spaces = lookup.replace("_", " ").replace("-", " ")
    lookup_spaces = " ".join(lookup_spaces.split())
    if lookup_spaces in CATEGORY_MAPPING:
        return CATEGORY_MAPPING[lookup_spaces], None

    # Try with spaces replaced by underscores
    lookup_underscores = lookup_spaces.replace(" ", "_")
    if lookup_underscores in CATEGORY_MAPPING:
        return CATEGORY_MAPPING[lookup_underscores], None

    return None, f"unknown category: '{value}'"


def normalize_country(value: Optional[str]) -> Optional[str]:
    """
    Normalize a country name to a standard form.

    Args:
        value: Raw country string (may have extra spaces, inconsistent casing).

    Returns:
        Normalized country name, or the cleaned input if not in our mapping.
        None if input is empty/None.
    """
    if value is None or not str(value).strip():
        return None

    cleaned = " ".join(str(value).split()).strip()
    lookup = cleaned.lower()

    return COUNTRY_MAPPING.get(lookup, cleaned.title())


def coerce_severity(value: object) -> Tuple[Optional[int], Optional[str]]:
    """
    Coerce a severity value to an integer in range [1, 5].

    Args:
        value: Raw severity (may be int, float, str, or None).

    Returns:
        (severity_int, error_reason) — error_reason is set if invalid.
    """
    if value is None:
        return None, "missing severity"

    try:
        num = int(float(str(value).strip()))
    except (ValueError, TypeError):
        return None, f"non-numeric severity: '{value}'"

    if num < 1:
        return None, f"severity below minimum: {num} < 1"
    if num > 5:
        return None, f"severity above maximum: {num} > 5"

    return num, None


def coerce_confidence(value: object) -> Tuple[Optional[float], Optional[str]]:
    """
    Coerce a confidence value to a float in range [0.0, 1.0].

    Args:
        value: Raw confidence (may be float, str, or None).

    Returns:
        (confidence_float, error_reason) — error_reason is set if invalid.
    """
    if value is None:
        return None, "missing confidence"

    try:
        num = float(str(value).strip())
    except (ValueError, TypeError):
        return None, f"non-numeric confidence: '{value}'"

    if num < 0.0:
        return None, f"negative confidence: {num}"
    if num > 1.0:
        return None, f"confidence above 1.0: {num}"

    return num, None


def normalize_description(value: Optional[str]) -> Optional[str]:
    """
    Normalize a description string for dedup comparison.

    Steps:
        1. Strip leading/trailing whitespace
        2. Collapse internal multiple spaces
        3. Lowercase

    Args:
        value: Raw description.

    Returns:
        Normalized description, or None if empty.
    """
    if value is None:
        return None

    cleaned = " ".join(str(value).split()).strip().lower()
    return cleaned if cleaned else None
