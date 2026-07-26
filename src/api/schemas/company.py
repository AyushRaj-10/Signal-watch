"""
SignalWatch — Pydantic response schemas for the REST API.

Defines the response models for all API endpoints, ensuring consistent
JSON output structure and automatic OpenAPI documentation.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response for GET /health."""
    status: str = "ok"


class CompanyListItem(BaseModel):
    """A single company in the list endpoint response."""
    company_id: str = Field(..., description="Normalized company name as URL-safe ID")
    company_name: str = Field(..., description="Display name of the company")
    risk_score: float = Field(..., description="Risk score (0-100)")
    event_count: int = Field(..., description="Number of events for this company")
    last_event_date: Optional[str] = Field(None, description="Date of most recent event")
    category_diversity: int = Field(..., description="Number of distinct event categories")


class CompanyListResponse(BaseModel):
    """Response for GET /companies."""
    page: int
    page_size: int
    total: int
    results: List[CompanyListItem]


class ScoreBreakdown(BaseModel):
    """Breakdown of risk score components."""
    frequency_component: float
    severity_component: float
    recency_component: float
    diversity_component: float
    weights_used: Dict[str, float]


class CompanyDetailResponse(BaseModel):
    """Response for GET /companies/{company_id}."""
    company_id: str
    company_name: str
    risk_score: float
    score_breakdown: ScoreBreakdown
    event_count: int
    last_event_date: Optional[str] = None
    category_diversity: int
    event_categories: List[str] = []
    avg_severity: Optional[float] = None
    avg_confidence: Optional[float] = None


class EventItem(BaseModel):
    """A single event in the events endpoint response."""
    event_id: Optional[str] = None
    event_type: str = Field(..., description="Normalized event category")
    event_date: Optional[str] = None
    severity: Optional[int] = None
    confidence: Optional[float] = None
    source: Optional[str] = None
    country: Optional[str] = None
    description: Optional[str] = None


class CompanyEventsResponse(BaseModel):
    """Response for GET /companies/{company_id}/events."""
    company_id: str
    page: int
    page_size: int
    total: int
    results: List[EventItem]


class StatsResponse(BaseModel):
    """Response for GET /stats."""
    total_companies: int
    total_events: int
    mean_risk_score: float
    median_risk_score: float
    max_risk_score: float
    min_risk_score: float


class ErrorResponse(BaseModel):
    """Standard error response shape."""
    detail: str
