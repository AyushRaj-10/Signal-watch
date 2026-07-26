"""
SignalWatch — Company API routes.

Implements the endpoints defined in docs/06_API_SPECIFICATION.md:
  GET /companies           — list with pagination, sorting, filtering
  GET /companies/{id}      — detail with score breakdown
  GET /companies/{id}/events — individual events for a company
"""

from enum import Enum
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from src.api.dependencies import get_company_events, get_company_lookup
from src.api.schemas.company import (
    CompanyDetailResponse,
    CompanyEventsResponse,
    CompanyListItem,
    CompanyListResponse,
    EventItem,
    ScoreBreakdown,
)

router = APIRouter()


class SortField(str, Enum):
    risk_score = "risk_score"
    event_count = "event_count"
    company_name = "company_name"


class SortOrder(str, Enum):
    asc = "asc"
    desc = "desc"


@router.get("/companies", response_model=CompanyListResponse)
async def list_companies(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Results per page (max 100)"),
    sort_by: SortField = Query(SortField.risk_score, description="Sort field"),
    order: SortOrder = Query(SortOrder.desc, description="Sort order"),
    min_score: Optional[float] = Query(None, ge=0, le=100, description="Minimum risk score"),
    max_score: Optional[float] = Query(None, ge=0, le=100, description="Maximum risk score"),
    q: Optional[str] = Query(None, description="Case-insensitive company name search"),
):
    """List companies with risk scores. Supports pagination, sorting, and filtering."""
    lookup = get_company_lookup()
    companies = list(lookup.values())

    # --- Filtering ---
    if min_score is not None:
        companies = [c for c in companies if c["risk_score"] >= min_score]
    if max_score is not None:
        companies = [c for c in companies if c["risk_score"] <= max_score]
    if q:
        q_lower = q.lower()
        companies = [
            c for c in companies
            if q_lower in c["company_name"].lower()
            or q_lower in c.get("company_name_normalized", "").lower()
        ]

    # --- Sorting ---
    sort_key = sort_by.value
    if sort_key == "company_name":
        sort_key = "company_name_normalized"

    reverse = order == SortOrder.desc
    companies.sort(
        key=lambda c: (c.get(sort_key) or 0, c.get("company_id", "")),
        reverse=reverse,
    )

    # --- Pagination ---
    total = len(companies)
    start = (page - 1) * page_size
    end = start + page_size
    page_results = companies[start:end]

    return CompanyListResponse(
        page=page,
        page_size=page_size,
        total=total,
        results=[
            CompanyListItem(
                company_id=c["company_id"],
                company_name=c["company_name"],
                risk_score=c["risk_score"],
                event_count=c["event_count"],
                last_event_date=c.get("last_event_date"),
                category_diversity=c["category_diversity"],
            )
            for c in page_results
        ],
    )


@router.get("/companies/{company_id}", response_model=CompanyDetailResponse)
async def get_company(company_id: str):
    """Get full detail for one company, including risk score breakdown."""
    lookup = get_company_lookup()

    company = lookup.get(company_id)
    if company is None:
        raise HTTPException(
            status_code=404,
            detail=f"Company '{company_id}' not found",
        )

    return CompanyDetailResponse(
        company_id=company["company_id"],
        company_name=company["company_name"],
        risk_score=company["risk_score"],
        score_breakdown=ScoreBreakdown(
            frequency_component=company["frequency_component"],
            severity_component=company["severity_component"],
            recency_component=company["recency_component"],
            diversity_component=company["diversity_component"],
            weights_used=company["weights_used"],
        ),
        event_count=company["event_count"],
        last_event_date=company.get("last_event_date"),
        category_diversity=company["category_diversity"],
        event_categories=company.get("event_categories", []),
        avg_severity=company.get("avg_severity"),
        avg_confidence=company.get("avg_confidence"),
    )


@router.get(
    "/companies/{company_id}/events",
    response_model=CompanyEventsResponse,
)
async def get_company_events_route(
    company_id: str,
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Results per page (max 100)"),
):
    """Get the individual cleaned/deduped events that fed into a company's score."""
    lookup = get_company_lookup()

    if company_id not in lookup:
        raise HTTPException(
            status_code=404,
            detail=f"Company '{company_id}' not found",
        )

    events = get_company_events(company_id)

    # Pagination
    total = len(events)
    start = (page - 1) * page_size
    end = start + page_size
    page_events = events[start:end]

    return CompanyEventsResponse(
        company_id=company_id,
        page=page,
        page_size=page_size,
        total=total,
        results=[
            EventItem(
                event_id=e.get("event_id"),
                event_type=e.get("event_type", ""),
                event_date=e.get("event_date"),
                severity=e.get("severity"),
                confidence=e.get("confidence"),
                source=e.get("source"),
                country=e.get("country"),
                description=e.get("description"),
            )
            for e in page_events
        ],
    )
