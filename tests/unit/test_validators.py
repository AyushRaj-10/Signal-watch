"""
Tests for src/cleaning/validators.py

Covers validation rules with the 8 specific invalid record types
from the DATA_DICTIONARY plus happy-path scenarios.
"""

import pytest

from src.cleaning.validators import clean_and_validate, validate_record


# ─── Happy path ──────────────────────────────────────────────────────────────


def _make_valid_record(**overrides):
    """Create a valid record with sensible defaults."""
    record = {
        "event_id": "EVT-9999",
        "company_name": "Test Corp",
        "category": "cybersecurity",
        "severity": 3,
        "confidence": 0.85,
        "published_at": "2026-07-20T10:30:00Z",
        "country": "United States",
        "source": "api",
        "reporting_source": "Test Feed",
        "description": "A test event for validation.",
    }
    record.update(overrides)
    return record


class TestValidateRecord:
    def test_valid_record(self):
        record = _make_valid_record()
        is_valid, reasons = validate_record(record)
        assert is_valid
        assert reasons == []

    def test_blank_company_name(self):
        """DATA_DICTIONARY: blank company_name → reject."""
        record = _make_valid_record(company_name="")
        is_valid, reasons = validate_record(record)
        assert not is_valid
        assert any("company_name" in r for r in reasons)

    def test_null_company_name(self):
        """DATA_DICTIONARY: null company_name → reject."""
        record = _make_valid_record(company_name=None)
        is_valid, reasons = validate_record(record)
        assert not is_valid

    def test_severity_zero(self):
        """DATA_DICTIONARY: severity=0 → reject."""
        record = _make_valid_record(severity=0)
        is_valid, reasons = validate_record(record)
        assert not is_valid
        assert any("below minimum" in r for r in reasons)

    def test_severity_seven(self):
        """DATA_DICTIONARY: severity=7 → reject."""
        record = _make_valid_record(severity=7)
        is_valid, reasons = validate_record(record)
        assert not is_valid
        assert any("above maximum" in r for r in reasons)

    def test_severity_high_string(self):
        """DATA_DICTIONARY: severity='high' → reject."""
        record = _make_valid_record(severity="high")
        is_valid, reasons = validate_record(record)
        assert not is_valid
        assert any("non-numeric" in r for r in reasons)

    def test_confidence_above_one(self):
        """DATA_DICTIONARY: confidence=1.4 → reject."""
        record = _make_valid_record(confidence=1.4)
        is_valid, reasons = validate_record(record)
        assert not is_valid
        assert any("above 1.0" in r for r in reasons)

    def test_confidence_negative(self):
        """DATA_DICTIONARY: confidence=-0.2 → reject."""
        record = _make_valid_record(confidence=-0.2)
        is_valid, reasons = validate_record(record)
        assert not is_valid
        assert any("negative" in r for r in reasons)

    def test_not_a_date(self):
        """DATA_DICTIONARY: published_at='not-a-date' → reject."""
        record = _make_valid_record(published_at="not-a-date")
        is_valid, reasons = validate_record(record)
        assert not is_valid
        assert any("unparseable" in r for r in reasons)

    def test_severity_as_valid_string(self):
        """Severity '3' (string) should be accepted."""
        record = _make_valid_record(severity="3")
        is_valid, reasons = validate_record(record)
        assert is_valid

    def test_confidence_as_valid_string(self):
        """Confidence '0.85' (string) should be accepted."""
        record = _make_valid_record(confidence="0.85")
        is_valid, reasons = validate_record(record)
        assert is_valid

    def test_low_confidence_accepted(self):
        """Low confidence (e.g. 0.07) is valid — just a weak signal."""
        record = _make_valid_record(confidence=0.07)
        is_valid, reasons = validate_record(record)
        assert is_valid

    def test_missing_event_id_accepted(self):
        """event_id is optional — missing should not cause rejection."""
        record = _make_valid_record(event_id=None)
        is_valid, reasons = validate_record(record)
        assert is_valid

    def test_missing_country_accepted(self):
        """country is optional — missing should not cause rejection."""
        record = _make_valid_record(country=None)
        is_valid, reasons = validate_record(record)
        assert is_valid


# ─── clean_and_validate integration ──────────────────────────────────────────


class TestCleanAndValidate:
    def test_splits_valid_and_invalid(self):
        records = [
            _make_valid_record(event_id="EVT-1"),
            _make_valid_record(event_id="EVT-2", severity=0),  # invalid
            _make_valid_record(event_id="EVT-3"),
        ]
        clean, quarantined = clean_and_validate(records)
        assert len(clean) == 2
        assert len(quarantined) == 1
        assert quarantined[0]["event_id"] == "EVT-2"
        assert "_quarantine_reasons" in quarantined[0]

    def test_all_valid(self):
        records = [_make_valid_record(event_id=f"EVT-{i}") for i in range(5)]
        clean, quarantined = clean_and_validate(records)
        assert len(clean) == 5
        assert len(quarantined) == 0

    def test_clean_record_has_normalized_fields(self):
        records = [_make_valid_record(
            company_name="  cobalt  financial  group ",
            category="CYBER_SECURITY",
        )]
        clean, _ = clean_and_validate(records)
        assert len(clean) == 1
        assert clean[0]["company_name_normalized"] == "Cobalt Financial Group"
        assert clean[0]["category_normalized"] == "cybersecurity"
        assert clean[0]["company_name_original"] == "  cobalt  financial  group "
