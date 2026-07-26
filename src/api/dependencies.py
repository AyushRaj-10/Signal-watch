"""
SignalWatch — FastAPI startup dependencies.

Loads the final dataset once at application startup and provides
it to route handlers via dependency injection.
"""

import json
import os
import re
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI

from src.utils.config import project_root, get_setting
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Module-level data stores — populated at startup
_companies_df: Optional[pd.DataFrame] = None
_events_df: Optional[pd.DataFrame] = None
_company_lookup: Dict[str, Dict[str, Any]] = {}
_events_by_company: Dict[str, List[Dict[str, Any]]] = {}


def _make_company_id(name: str) -> str:
    """Convert a normalized company name to a URL-safe ID."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load data at startup, cleanup at shutdown."""
    _load_data()
    yield
    # Cleanup (nothing to do for in-memory data)


def _load_data() -> None:
    """Load final_dataset.parquet and events_clean.parquet into memory."""
    global _companies_df, _events_df, _company_lookup, _events_by_company

    root = project_root()
    parquet_path = os.path.join(
        root, get_setting("outputs", "final_parquet", default="outputs/final_dataset.parquet"),
    )
    events_path = os.path.join(root, "outputs", "events_clean.parquet")

    if not os.path.exists(parquet_path):
        raise RuntimeError(
            f"Final dataset not found at {parquet_path}. "
            "Run 'scripts/run_pipeline.sh' first to generate it."
        )

    logger.info("Loading company data from %s", parquet_path)
    _companies_df = pd.read_parquet(parquet_path)

    # Build lookup dict indexed by company_id
    for _, row in _companies_df.iterrows():
        company_name = row.get("company_name_normalized", "")
        company_id = _make_company_id(company_name)

        # Parse event_categories and weights_used from JSON strings
        event_cats = row.get("event_categories", "[]")
        if isinstance(event_cats, str):
            try:
                event_cats = json.loads(event_cats)
            except (json.JSONDecodeError, TypeError):
                event_cats = []

        weights = row.get("weights_used", "{}")
        if isinstance(weights, str):
            try:
                weights = json.loads(weights)
            except (json.JSONDecodeError, TypeError):
                weights = {}

        last_event = row.get("last_event_date")
        if pd.notna(last_event):
            if isinstance(last_event, pd.Timestamp):
                last_event = last_event.strftime("%Y-%m-%d")
            else:
                last_event = str(last_event)[:10]
        else:
            last_event = None

        _company_lookup[company_id] = {
            "company_id": company_id,
            "company_name": row.get("company_name", company_name),
            "company_name_normalized": company_name,
            "risk_score": float(row.get("risk_score", 0)),
            "event_count": int(row.get("event_count", 0)),
            "last_event_date": last_event,
            "category_diversity": int(row.get("category_diversity", 0)),
            "event_categories": event_cats,
            "avg_severity": round(float(row.get("avg_severity", 0)), 2) if pd.notna(row.get("avg_severity")) else None,
            "avg_confidence": round(float(row.get("avg_confidence", 0)), 2) if pd.notna(row.get("avg_confidence")) else None,
            "frequency_component": float(row.get("frequency_component", 0)),
            "severity_component": float(row.get("severity_component", 0)),
            "recency_component": float(row.get("recency_component", 0)),
            "diversity_component": float(row.get("diversity_component", 0)),
            "weights_used": weights,
        }

    logger.info("Loaded %d companies into lookup", len(_company_lookup))

    # Load events if available
    if os.path.exists(events_path):
        _events_df = pd.read_parquet(events_path)
        for _, row in _events_df.iterrows():
            company_name = row.get("company_name_normalized", "")
            company_id = _make_company_id(company_name)

            event_date = row.get("published_at_parsed")
            if pd.notna(event_date):
                if isinstance(event_date, pd.Timestamp):
                    event_date = event_date.strftime("%Y-%m-%d")
                else:
                    event_date = str(event_date)[:10]
            else:
                event_date = None

            event = {
                "event_id": row.get("event_id"),
                "event_type": row.get("category_normalized", ""),
                "event_date": event_date,
                "severity": int(row["severity_clean"]) if pd.notna(row.get("severity_clean")) else None,
                "confidence": round(float(row["confidence_clean"]), 2) if pd.notna(row.get("confidence_clean")) else None,
                "source": row.get("source"),
                "country": row.get("country_normalized"),
                "description": row.get("description"),
            }

            if company_id not in _events_by_company:
                _events_by_company[company_id] = []
            _events_by_company[company_id].append(event)

        logger.info("Loaded %d events for %d companies", len(_events_df), len(_events_by_company))
    else:
        logger.warning("Events file not found at %s — /events endpoints will return empty", events_path)


def get_companies_df() -> pd.DataFrame:
    """Return the loaded companies DataFrame."""
    if _companies_df is None:
        raise RuntimeError("Data not loaded — call _load_data() first")
    return _companies_df


def get_company_lookup() -> Dict[str, Dict[str, Any]]:
    """Return the company lookup dict indexed by company_id."""
    return _company_lookup


def get_company_events(company_id: str) -> List[Dict[str, Any]]:
    """Return events for a given company_id."""
    return _events_by_company.get(company_id, [])
