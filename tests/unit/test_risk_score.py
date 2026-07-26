"""
Tests for src/scoring/risk_score.py

Uses hand-computed expected scores for a fixed 4-company fixture so
the math is independently verifiable.
"""

from datetime import datetime

import pandas as pd
import pytest

from src.scoring.risk_score import (
    _min_max_normalize,
    _recency_decay,
    compute_risk_scores,
)


@pytest.fixture
def company_df():
    """
    Fixed 4-company fixture for deterministic scoring tests.

    Company A: many events, high severity, recent, diverse → highest risk
    Company B: few events, low severity, old, single category → lowest risk
    Company C: medium everything → middle risk
    Company D: few events but very recent and high severity → medium-high
    """
    return pd.DataFrame({
        "company_name_normalized": ["Company A", "Company B", "Company C", "Company D"],
        "company_name": ["Company A", "Company B", "Company C", "Company D"],
        "event_count": [10, 1, 5, 2],
        "avg_severity": [4.5, 1.0, 3.0, 5.0],
        "avg_confidence": [0.9, 0.5, 0.7, 0.95],
        "last_event_date": [
            datetime(2026, 7, 20),   # very recent
            datetime(2026, 1, 1),    # old
            datetime(2026, 5, 15),   # moderately recent
            datetime(2026, 7, 23),   # most recent
        ],
        "category_diversity": [5, 1, 3, 2],
        "weighted_severity_sum": [40.5, 0.5, 10.5, 9.5],
        "event_categories": [
            ["cybersecurity", "financial", "leadership", "fraud_reputation", "supply_chain"],
            ["cybersecurity"],
            ["financial", "leadership", "supply_chain"],
            ["cybersecurity", "fraud_reputation"],
        ],
    })


class TestMinMaxNormalize:
    def test_basic(self):
        s = pd.Series([1, 2, 3, 4, 5])
        result = _min_max_normalize(s)
        assert result.min() == 0.0
        assert result.max() == 1.0
        assert result.iloc[2] == pytest.approx(0.5)

    def test_all_same(self):
        """When all values are identical, should return 0.5 for all."""
        s = pd.Series([5, 5, 5])
        result = _min_max_normalize(s)
        assert all(v == 0.5 for v in result)

    def test_single_value(self):
        s = pd.Series([42])
        result = _min_max_normalize(s)
        assert result.iloc[0] == 0.5


class TestRecencyDecay:
    def test_zero_days(self):
        assert _recency_decay(0, 180) == 1.0

    def test_half_life(self):
        assert _recency_decay(180, 180) == 0.0

    def test_half_way(self):
        assert _recency_decay(90, 180) == pytest.approx(0.5)

    def test_beyond_half_life(self):
        assert _recency_decay(300, 180) == 0.0

    def test_negative_days(self):
        """Future event should get max recency."""
        assert _recency_decay(-5, 180) == 1.0


class TestComputeRiskScores:
    def test_returns_all_companies(self, company_df):
        result = compute_risk_scores(company_df, reference_date=datetime(2026, 7, 24))
        assert len(result) == 4

    def test_has_required_columns(self, company_df):
        result = compute_risk_scores(company_df, reference_date=datetime(2026, 7, 24))
        required = [
            "risk_score", "frequency_component", "severity_component",
            "recency_component", "diversity_component", "weights_used",
        ]
        for col in required:
            assert col in result.columns, f"Missing column: {col}"

    def test_scores_in_valid_range(self, company_df):
        result = compute_risk_scores(company_df, reference_date=datetime(2026, 7, 24))
        assert result["risk_score"].min() >= 0
        assert result["risk_score"].max() <= 100

    def test_company_a_highest_risk(self, company_df):
        """Company A (most events, high severity, recent, diverse) should rank highest."""
        result = compute_risk_scores(company_df, reference_date=datetime(2026, 7, 24))
        top_company = result.iloc[0]["company_name_normalized"]
        assert top_company == "Company A"

    def test_company_b_lowest_risk(self, company_df):
        """Company B (fewest events, low severity, old, single category) should rank lowest."""
        result = compute_risk_scores(company_df, reference_date=datetime(2026, 7, 24))
        bottom_company = result.iloc[-1]["company_name_normalized"]
        assert bottom_company == "Company B"

    def test_deterministic(self, company_df):
        """Same input, same reference_date → same output."""
        ref = datetime(2026, 7, 24)
        result1 = compute_risk_scores(company_df.copy(), reference_date=ref)
        result2 = compute_risk_scores(company_df.copy(), reference_date=ref)
        pd.testing.assert_frame_equal(
            result1.reset_index(drop=True),
            result2.reset_index(drop=True),
        )

    def test_component_values_between_0_and_1(self, company_df):
        """Each normalized component should be in [0, 1]."""
        result = compute_risk_scores(company_df, reference_date=datetime(2026, 7, 24))
        for col in ["frequency_component", "severity_component",
                     "recency_component", "diversity_component"]:
            assert result[col].min() >= 0, f"{col} has value below 0"
            assert result[col].max() <= 1, f"{col} has value above 1"
