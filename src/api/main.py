"""
SignalWatch — FastAPI application entrypoint.

Start with:
    uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload

Auto-docs at /docs (Swagger) and /redoc.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.dependencies import lifespan, get_company_lookup
from src.api.routes.companies import router as companies_router
from src.api.schemas.company import HealthResponse, StatsResponse

app = FastAPI(
    title="SignalWatch Risk API",
    description=(
        "REST API serving per-company risk scores computed from cleaned, "
        "deduplicated, and aggregated public event data."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# Enable permissive CORS for local dev (take-home demo, not production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(companies_router, tags=["Companies"])


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    """Simple liveness check."""
    return HealthResponse(status="ok")


@app.get("/stats", response_model=StatsResponse, tags=["Stats"])
async def get_stats():
    """Aggregate statistics across the whole dataset."""
    lookup = get_company_lookup()

    if not lookup:
        return StatsResponse(
            total_companies=0,
            total_events=0,
            mean_risk_score=0.0,
            median_risk_score=0.0,
            max_risk_score=0.0,
            min_risk_score=0.0,
        )

    companies = list(lookup.values())
    scores = [c["risk_score"] for c in companies]
    scores.sort()

    total_events = sum(c["event_count"] for c in companies)
    n = len(scores)
    median = scores[n // 2] if n % 2 else (scores[n // 2 - 1] + scores[n // 2]) / 2

    return StatsResponse(
        total_companies=len(companies),
        total_events=total_events,
        mean_risk_score=round(sum(scores) / n, 1),
        median_risk_score=round(median, 1),
        max_risk_score=max(scores),
        min_risk_score=min(scores),
    )
