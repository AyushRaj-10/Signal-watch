"""
Tests for src/dedup/deduplicator.py

Covers:
- Exact duplicate detection
- Near-duplicate via description similarity
- False-positive guard (different companies, similar names)
- Survivorship rule (completeness, confidence, source preference)
"""

import pytest

from src.dedup.deduplicator import deduplicate


def _make_record(
    event_id="EVT-001",
    company_name_normalized="Cobalt Financial Group",
    category_normalized="cybersecurity",
    description_normalized="a denial-of-service attack disrupted the payments reconciliation service for several hours.",
    severity_clean=3,
    confidence_clean=0.85,
    source="api",
    **kwargs,
):
    """Create a cleaned record with normalized fields for dedup testing."""
    record = {
        "event_id": event_id,
        "company_name": company_name_normalized,
        "company_name_normalized": company_name_normalized,
        "category_normalized": category_normalized,
        "description_normalized": description_normalized,
        "description": description_normalized,
        "severity_clean": severity_clean,
        "confidence_clean": confidence_clean,
        "source": source,
        "published_at": "2026-07-20",
        "country": "United States",
        "reporting_source": "Test Feed",
        "category": category_normalized,
        "severity": severity_clean,
        "confidence": confidence_clean,
        "published_at_parsed": None,
    }
    record.update(kwargs)
    return record


class TestExactDuplicate:
    def test_exact_duplicates_collapsed(self):
        """Two records with identical (company, category, description) → one survivor."""
        records = [
            _make_record(event_id="EVT-001", source="api"),
            _make_record(event_id="EVT-002", source="csv"),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 1
        assert len(report) == 1

    def test_no_duplicates(self):
        """Records with different descriptions → no dedup."""
        records = [
            _make_record(event_id="EVT-001", description_normalized="attack on system a"),
            _make_record(event_id="EVT-002", description_normalized="breach in system b"),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 2
        assert len(report) == 0


class TestNearDuplicate:
    def test_similar_descriptions_merged(self):
        """Near-duplicate descriptions (>= threshold) are merged."""
        records = [
            _make_record(
                event_id="EVT-001",
                description_normalized="a denial-of-service attack disrupted the payments reconciliation service for several hours.",
            ),
            _make_record(
                event_id="EVT-002",
                description_normalized="a denial-of-service attack disrupted the payments reconciliation service for several hours. ",
            ),
        ]
        survivors, report = deduplicate(records, description_threshold=85)
        assert len(survivors) == 1

    def test_different_categories_not_merged(self):
        """Same company, similar description, but different category → NOT merged."""
        records = [
            _make_record(
                event_id="EVT-001",
                category_normalized="cybersecurity",
                description_normalized="a serious incident occurred",
            ),
            _make_record(
                event_id="EVT-002",
                category_normalized="fraud_reputation",
                description_normalized="a serious incident occurred",
            ),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 2


class TestFalsePositiveGuard:
    def test_different_companies_not_merged(self):
        """Two different companies with similar descriptions → NOT merged."""
        records = [
            _make_record(
                event_id="EVT-001",
                company_name_normalized="Cobalt Financial Group",
                description_normalized="quarterly results showed a shortfall.",
            ),
            _make_record(
                event_id="EVT-002",
                company_name_normalized="Helios Semiconductors",
                description_normalized="quarterly results showed a shortfall.",
            ),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 2


class TestSurvivorshipRule:
    def test_prefers_more_complete_record(self):
        """Record with fewer null fields is preferred."""
        records = [
            _make_record(event_id="EVT-001", country=None, reporting_source=None),
            _make_record(event_id="EVT-002", country="Germany", reporting_source="Feed"),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 1
        assert survivors[0]["event_id"] == "EVT-002"

    def test_prefers_higher_confidence(self):
        """Higher confidence wins when completeness is equal."""
        records = [
            _make_record(event_id="EVT-001", confidence_clean=0.5),
            _make_record(event_id="EVT-002", confidence_clean=0.9),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 1
        assert survivors[0]["event_id"] == "EVT-002"

    def test_prefers_api_over_csv(self):
        """API source preferred over CSV when other factors are equal."""
        records = [
            _make_record(event_id="EVT-001", source="csv", confidence_clean=0.85),
            _make_record(event_id="EVT-002", source="api", confidence_clean=0.85),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 1
        assert survivors[0]["source"] == "api"

    def test_deterministic_tiebreak(self):
        """When all else is equal, earliest event_id wins."""
        records = [
            _make_record(event_id="EVT-003"),
            _make_record(event_id="EVT-001"),
            _make_record(event_id="EVT-002"),
        ]
        survivors, report = deduplicate(records)
        assert len(survivors) == 1
        assert survivors[0]["event_id"] == "EVT-001"
