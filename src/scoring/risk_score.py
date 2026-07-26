"""
SignalWatch — Per-company risk scoring.

Computes a deterministic, explainable risk score for each company based on
their event history. The formula and weights are configurable via
config/scoring.yaml.

Formula:
    risk_score = 100 * (
        w_frequency * min_max_norm(event_count) +
        w_severity  * min_max_norm(avg_severity * avg_confidence) +
        w_recency   * recency_decay(days_since_last_event) +
        w_diversity * min_max_norm(category_diversity)
    )

Each component is normalized to [0, 1] via min-max across the company population.
The final score is in [0, 100]. A higher score = higher risk.
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from src.utils.config import load_scoring_config
from src.utils.logger import get_logger

logger = get_logger(__name__)


def compute_risk_scores(
    company_df: pd.DataFrame,
    reference_date: Optional[datetime] = None,
) -> pd.DataFrame:
    """
    Compute risk scores for all companies.

    Args:
        company_df: pandas DataFrame with per-company aggregates from Spark.
            Expected columns: company_name_normalized, event_count,
            avg_severity, avg_confidence, last_event_date, category_diversity.
        reference_date: Date to measure recency against. Default: now().

    Returns:
        Input DataFrame augmented with risk_score and component breakdown columns.
    """
    config = load_scoring_config()
    weights = config.get("weights", {})
    recency_cfg = config.get("recency", {})

    w_freq = weights.get("w_frequency", 0.30)
    w_sev = weights.get("w_severity", 0.30)
    w_rec = weights.get("w_recency", 0.20)
    w_div = weights.get("w_diversity", 0.20)
    half_life = recency_cfg.get("half_life_days", 180)

    # Reference date for recency calculation
    ref_date_str = recency_cfg.get("reference_date")
    if reference_date is None:
        if ref_date_str:
            reference_date = datetime.strptime(ref_date_str, "%Y-%m-%d")
        else:
            reference_date = datetime.now()

    logger.info(
        "Computing risk scores: weights=(freq=%.2f, sev=%.2f, rec=%.2f, div=%.2f), "
        "half_life=%d days, reference_date=%s",
        w_freq, w_sev, w_rec, w_div, half_life, reference_date.date(),
    )

    df = company_df.copy()

    # --- Raw metrics ---
    df["severity_weighted"] = df["avg_severity"] * df["avg_confidence"]

    df["days_since_last_event"] = df["last_event_date"].apply(
        lambda dt: _days_since(dt, reference_date)
    )

    # --- Normalize to [0, 1] via min-max ---
    df["freq_norm"] = _min_max_normalize(df["event_count"])
    df["sev_norm"] = _min_max_normalize(df["severity_weighted"])
    df["div_norm"] = _min_max_normalize(df["category_diversity"])

    # Recency: closer to reference_date = higher score
    df["rec_norm"] = df["days_since_last_event"].apply(
        lambda d: _recency_decay(d, half_life)
    )

    # --- Combine into final score ---
    df["risk_score"] = (
        w_freq * df["freq_norm"]
        + w_sev * df["sev_norm"]
        + w_rec * df["rec_norm"]
        + w_div * df["div_norm"]
    ) * 100

    # Round to 1 decimal place
    df["risk_score"] = df["risk_score"].round(1)

    # --- Store component breakdown for API/README ---
    df["frequency_component"] = df["freq_norm"].round(4)
    df["severity_component"] = df["sev_norm"].round(4)
    df["recency_component"] = df["rec_norm"].round(4)
    df["diversity_component"] = df["div_norm"].round(4)

    df["weights_used"] = [{
        "w_frequency": w_freq,
        "w_severity": w_sev,
        "w_recency": w_rec,
        "w_diversity": w_div,
    }] * len(df)

    # Sort by risk score descending
    df = df.sort_values("risk_score", ascending=False).reset_index(drop=True)

    logger.info(
        "Risk scores computed for %d companies. Range: %.1f – %.1f",
        len(df), df["risk_score"].min(), df["risk_score"].max(),
    )

    return df


def _min_max_normalize(series: pd.Series) -> pd.Series:
    """
    Min-max normalize a pandas Series to [0, 1].

    If all values are identical, returns 0.5 for all (avoids division by zero).
    """
    min_val = series.min()
    max_val = series.max()

    if max_val == min_val:
        return pd.Series([0.5] * len(series), index=series.index)

    return (series - min_val) / (max_val - min_val)


def _recency_decay(days_since: float, half_life: int) -> float:
    """
    Compute a recency score using linear decay.

    Score = max(0, 1 - days_since / half_life)
    Events at day 0 score 1.0; events at half_life days score 0.0.

    Args:
        days_since: Days between the event and the reference date.
        half_life: Number of days at which recency score reaches 0.

    Returns:
        Float in [0, 1].
    """
    if days_since < 0:
        return 1.0  # future dates get max recency
    return max(0.0, 1.0 - days_since / half_life)


def _days_since(event_date: Any, reference_date: datetime) -> float:
    """Calculate days between event_date and reference_date, handling type variations."""
    if event_date is None:
        return float("inf")

    if isinstance(event_date, pd.Timestamp):
        event_dt = event_date.to_pydatetime()
    elif isinstance(event_date, datetime):
        event_dt = event_date
    else:
        try:
            event_dt = pd.Timestamp(event_date).to_pydatetime()
        except Exception:
            return float("inf")

    # Make both timezone-naive for comparison
    if event_dt.tzinfo is not None:
        event_dt = event_dt.replace(tzinfo=None)
    if reference_date.tzinfo is not None:
        reference_date = reference_date.replace(tzinfo=None)

    return (reference_date - event_dt).total_seconds() / 86400
