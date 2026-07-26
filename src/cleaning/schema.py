"""
SignalWatch — Canonical event schema.

Defines the unified schema for events after ingestion from both API and CSV sources.
Used as a reference for field names — not enforced via Pydantic validation at ingestion
(validation is done separately in validators.py).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


# The six canonical event categories
CANONICAL_CATEGORIES = frozenset({
    "cybersecurity",
    "legal_regulatory",
    "financial",
    "supply_chain",
    "leadership",
    "fraud_reputation",
})

# Mapping from variant strings to canonical category names
CATEGORY_MAPPING = {
    # cybersecurity
    "cybersecurity": "cybersecurity",
    "cyber security": "cybersecurity",
    "cyber_security": "cybersecurity",
    "cyber-security": "cybersecurity",
    "cyber": "cybersecurity",
    # legal_regulatory
    "legal_regulatory": "legal_regulatory",
    "legal-regulatory": "legal_regulatory",
    "regulatory": "legal_regulatory",
    "legal": "legal_regulatory",
    # financial
    "financial": "financial",
    "financial_distress": "financial",
    "financial distress": "financial",
    "finance": "financial",
    # supply_chain
    "supply_chain": "supply_chain",
    "supply-chain": "supply_chain",
    "supply chain": "supply_chain",
    "supplychain": "supply_chain",
    # leadership
    "leadership": "leadership",
    "leadership_change": "leadership",
    "management": "leadership",
    # fraud_reputation
    "fraud_reputation": "fraud_reputation",
    "fraud reputation": "fraud_reputation",
    "fraud": "fraud_reputation",
    "reputation": "fraud_reputation",
}

# Known country name variants → normalized form
COUNTRY_MAPPING = {
    "usa": "United States",
    "u.s.a.": "United States",
    "united states": "United States",
    "uk": "United Kingdom",
    "united kingdom": "United Kingdom",
    "uae": "United Arab Emirates",
    "united arab emirates": "United Arab Emirates",
    "aus": "Australia",
    "australia": "Australia",
    "india": "India",
    "germany": "Germany",
    "japan": "Japan",
    "singapore": "Singapore",
}


@dataclass
class RawEvent:
    """
    Represents a single event record in its raw (pre-validation) form.

    Fields mirror the 9 columns from both API and CSV sources plus metadata.
    """

    event_id: Optional[str] = None
    company_name: Optional[str] = None
    category: Optional[str] = None
    severity: Optional[object] = None        # may arrive as int, str, etc.
    confidence: Optional[object] = None       # may arrive as float, str, etc.
    published_at: Optional[str] = None
    country: Optional[str] = None
    reporting_source: Optional[str] = None    # the original source field value
    description: Optional[str] = None
    source: str = "unknown"                   # data lineage: "api" or "csv"

    # Added during cleaning
    company_name_original: Optional[str] = None
    company_name_normalized: Optional[str] = None
    category_normalized: Optional[str] = None
    country_normalized: Optional[str] = None
    published_at_parsed: Optional[datetime] = None
    severity_clean: Optional[int] = None
    confidence_clean: Optional[float] = None
    description_normalized: Optional[str] = None


# Required fields — records missing any of these are quarantined
REQUIRED_FIELDS = ["company_name", "category", "severity", "confidence", "published_at"]
