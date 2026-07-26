"""
Tests for src/cleaning/normalizers.py

Covers all normalizer functions with edge cases from the real data:
- 6+ date formats, unparseable dates, future dates
- Company name variants (whitespace, suffixes, casing)
- Category variants → canonical mapping
- Severity/confidence edge cases (strings, out-of-range, non-numeric)
"""

from datetime import datetime

import pytest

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


# ─── parse_date ───────────────────────────────────────────────────────────────


class TestParseDate:
    def test_iso8601_with_z(self):
        dt, err = parse_date("2026-07-20T10:30:00Z")
        assert err is None
        assert dt.year == 2026 and dt.month == 7 and dt.day == 20

    def test_space_separated(self):
        dt, err = parse_date("2026-07-20 10:30:00")
        assert err is None
        assert dt.day == 20

    def test_slash_separated(self):
        dt, err = parse_date("2026/07/20 10:30")
        assert err is None
        assert dt.month == 7 and dt.day == 20

    def test_dd_mm_yyyy(self):
        dt, err = parse_date("20-07-2026")
        assert err is None
        assert dt.day == 20 and dt.month == 7

    def test_long_month_name(self):
        dt, err = parse_date("July 3, 2026")
        assert err is None
        assert dt.month == 7 and dt.day == 3

    def test_short_month_name(self):
        dt, err = parse_date("03 Jul 2026")
        assert err is None
        assert dt.month == 7 and dt.day == 3

    def test_not_a_date(self):
        dt, err = parse_date("not-a-date")
        assert dt is None
        assert "unparseable" in err

    def test_none(self):
        dt, err = parse_date(None)
        assert dt is None
        assert "empty" in err

    def test_empty_string(self):
        dt, err = parse_date("")
        assert dt is None
        assert "empty" in err

    def test_dd_mm_yyyy_real_data(self):
        """Real data: 29-06-2026 should be June 29"""
        dt, err = parse_date("29-06-2026")
        assert err is None
        assert dt.day == 29 and dt.month == 6


class TestValidateDateRange:
    def test_normal_date(self):
        dt = datetime(2026, 7, 20)
        assert validate_date_range(dt) is None

    def test_too_old(self):
        dt = datetime(1980, 1, 1)
        reason = validate_date_range(dt)
        assert "too old" in reason

    def test_far_future(self):
        dt = datetime(2099, 1, 1)
        reason = validate_date_range(dt)
        assert "future" in reason


# ─── normalize_company_name ───────────────────────────────────────────────────


class TestNormalizeCompanyName:
    def test_basic(self):
        name, orig = normalize_company_name("Cobalt Financial Group")
        assert name == "Cobalt Financial Group"

    def test_extra_spaces(self):
        name, orig = normalize_company_name("  Cobalt  Financial  Group ")
        assert name == "Cobalt Financial Group"
        assert orig == "  Cobalt  Financial  Group "

    def test_leading_space(self):
        name, _ = normalize_company_name(" Helios Semiconductors")
        assert name == "Helios Semiconductors"

    def test_lowercase(self):
        name, _ = normalize_company_name("cedarwood foods")
        assert name == "Cedarwood Foods"

    def test_uppercase(self):
        name, _ = normalize_company_name("COBALT FINANCIAL GROUP")
        assert name == "Cobalt Financial Group"

    def test_ltd_suffix(self):
        name, _ = normalize_company_name("Meridian Health Systems Ltd.")
        assert name == "Meridian Health Systems"

    def test_pvt_ltd_suffix(self):
        name, _ = normalize_company_name("Peregrine Capital Ltd.")
        assert name == "Peregrine Capital"

    def test_trailing_comma(self):
        name, _ = normalize_company_name("Cobalt Financial Group,")
        assert name == "Cobalt Financial Group"

    def test_none(self):
        name, _ = normalize_company_name(None)
        assert name is None

    def test_empty(self):
        name, orig = normalize_company_name("")
        assert name is None


# ─── normalize_category ──────────────────────────────────────────────────────


class TestNormalizeCategory:
    @pytest.mark.parametrize("raw,expected", [
        ("cybersecurity", "cybersecurity"),
        ("Cyber Security", "cybersecurity"),
        ("CYBER_SECURITY", "cybersecurity"),
        ("cyber", "cybersecurity"),
        ("cyber-security", "cybersecurity"),
        ("legal_regulatory", "legal_regulatory"),
        ("REGULATORY", "legal_regulatory"),
        ("legal", "legal_regulatory"),
        ("legal-regulatory", "legal_regulatory"),
        ("financial", "financial"),
        ("FINANCIAL_DISTRESS", "financial"),
        ("financial distress", "financial"),
        ("finance", "financial"),
        ("Financial", "financial"),
        ("supply_chain", "supply_chain"),
        ("SUPPLY-CHAIN", "supply_chain"),
        ("supply chain", "supply_chain"),
        ("Supply Chain", "supply_chain"),
        ("supplychain", "supply_chain"),
        ("leadership", "leadership"),
        ("LEADERSHIP_CHANGE", "leadership"),
        ("management", "leadership"),
        ("Leadership", "leadership"),
        ("fraud_reputation", "fraud_reputation"),
        ("FRAUD", "fraud_reputation"),
        ("reputation", "fraud_reputation"),
        ("Fraud Reputation", "fraud_reputation"),
    ])
    def test_known_variants(self, raw, expected):
        result, err = normalize_category(raw)
        assert result == expected, f"'{raw}' → expected '{expected}', got '{result}'"
        assert err is None

    def test_unknown_category(self):
        result, err = normalize_category("alien_invasion")
        assert result is None
        assert "unknown" in err

    def test_none(self):
        result, err = normalize_category(None)
        assert result is None


# ─── normalize_country ───────────────────────────────────────────────────────


class TestNormalizeCountry:
    @pytest.mark.parametrize("raw,expected", [
        ("USA", "United States"),
        ("usa", "United States"),
        ("U.S.A.", "United States"),
        ("United States", "United States"),
        ("UK", "United Kingdom"),
        ("United Kingdom", "United Kingdom"),
        ("UAE", "United Arab Emirates"),
        ("uae", "United Arab Emirates"),
        (" India ", "India"),
        ("GERMANY", "Germany"),
        ("germany", "Germany"),
        ("australia", "Australia"),
        ("singapore", "Singapore"),
    ])
    def test_known_variants(self, raw, expected):
        result = normalize_country(raw)
        assert result == expected

    def test_none(self):
        assert normalize_country(None) is None

    def test_empty(self):
        assert normalize_country("") is None


# ─── coerce_severity ─────────────────────────────────────────────────────────


class TestCoerceSeverity:
    def test_valid_int(self):
        sev, err = coerce_severity(3)
        assert sev == 3
        assert err is None

    def test_valid_string(self):
        sev, err = coerce_severity("4")
        assert sev == 4

    def test_zero(self):
        sev, err = coerce_severity(0)
        assert sev is None
        assert "below minimum" in err

    def test_above_range(self):
        sev, err = coerce_severity(7)
        assert sev is None
        assert "above maximum" in err

    def test_text(self):
        sev, err = coerce_severity("high")
        assert sev is None
        assert "non-numeric" in err

    def test_none(self):
        sev, err = coerce_severity(None)
        assert sev is None


# ─── coerce_confidence ───────────────────────────────────────────────────────


class TestCoerceConfidence:
    def test_valid_float(self):
        conf, err = coerce_confidence(0.85)
        assert conf == 0.85

    def test_valid_string(self):
        conf, err = coerce_confidence("0.85")
        assert conf == 0.85

    def test_above_1(self):
        conf, err = coerce_confidence(1.4)
        assert conf is None
        assert "above 1.0" in err

    def test_negative(self):
        conf, err = coerce_confidence(-0.2)
        assert conf is None
        assert "negative" in err

    def test_boundary_zero(self):
        conf, err = coerce_confidence(0.0)
        assert conf == 0.0
        assert err is None

    def test_boundary_one(self):
        conf, err = coerce_confidence(1.0)
        assert conf == 1.0
        assert err is None


# ─── normalize_description ───────────────────────────────────────────────────


class TestNormalizeDescription:
    def test_basic(self):
        result = normalize_description("A denial-of-service attack disrupted...")
        assert result == "a denial-of-service attack disrupted..."

    def test_leading_space(self):
        """Real data has some descriptions with leading spaces."""
        result = normalize_description(" A denial-of-service attack")
        assert result == "a denial-of-service attack"

    def test_trailing_space(self):
        result = normalize_description("some text ")
        assert result == "some text"

    def test_none(self):
        assert normalize_description(None) is None
