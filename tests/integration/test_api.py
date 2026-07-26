"""
Tests for src/api — FastAPI endpoint integration tests.

Uses httpx TestClient to test API endpoints without a running server.
Requires pipeline outputs to exist (final_dataset.parquet + events_clean.parquet).
"""

import pytest
from fastapi.testclient import TestClient

from src.api.main import app


@pytest.fixture(scope="module")
def client():
    """Create a test client with the app lifespan (data loading)."""
    with TestClient(app) as c:
        yield c


class TestHealth:
    def test_health_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"


class TestListCompanies:
    def test_default_list(self, client):
        resp = client.get("/companies")
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert "total" in data
        assert "page" in data
        assert data["page"] == 1
        assert data["page_size"] == 20

    def test_pagination(self, client):
        resp = client.get("/companies?page=1&page_size=5")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["results"]) <= 5
        assert data["page_size"] == 5

    def test_sort_by_event_count(self, client):
        resp = client.get("/companies?sort_by=event_count&order=desc")
        assert resp.status_code == 200
        data = resp.json()
        counts = [r["event_count"] for r in data["results"]]
        assert counts == sorted(counts, reverse=True)

    def test_filter_min_score(self, client):
        resp = client.get("/companies?min_score=50")
        assert resp.status_code == 200
        data = resp.json()
        for r in data["results"]:
            assert r["risk_score"] >= 50

    def test_search_query(self, client):
        resp = client.get("/companies?q=cobalt")
        assert resp.status_code == 200
        data = resp.json()
        for r in data["results"]:
            assert "cobalt" in r["company_name"].lower()

    def test_invalid_page_size(self, client):
        resp = client.get("/companies?page_size=200")
        assert resp.status_code == 422  # Pydantic validation error


class TestCompanyDetail:
    def test_valid_company(self, client):
        # First get list to find a real company_id
        list_resp = client.get("/companies?page_size=1")
        company_id = list_resp.json()["results"][0]["company_id"]

        resp = client.get(f"/companies/{company_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["company_id"] == company_id
        assert "score_breakdown" in data
        assert "frequency_component" in data["score_breakdown"]

    def test_not_found(self, client):
        resp = client.get("/companies/nonexistent-company-xyz")
        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()


class TestCompanyEvents:
    def test_valid_company_events(self, client):
        # First get a real company_id
        list_resp = client.get("/companies?page_size=1")
        company_id = list_resp.json()["results"][0]["company_id"]

        resp = client.get(f"/companies/{company_id}/events")
        assert resp.status_code == 200
        data = resp.json()
        assert data["company_id"] == company_id
        assert "results" in data
        assert "total" in data

    def test_events_not_found(self, client):
        resp = client.get("/companies/nonexistent-company-xyz/events")
        assert resp.status_code == 404


class TestStats:
    def test_stats(self, client):
        resp = client.get("/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_companies"] > 0
        assert data["total_events"] > 0
        assert 0 <= data["mean_risk_score"] <= 100
