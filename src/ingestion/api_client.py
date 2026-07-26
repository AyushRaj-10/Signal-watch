"""
SignalWatch — Mock API client.

Fetches all event records from the mock API with automatic pagination
and exponential backoff retry on transient errors.
"""

import time
from typing import Any, Dict, List, Optional

import requests

from src.utils.config import get_setting, load_settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


class APIClientError(Exception):
    """Raised when the API client cannot recover from errors."""


def fetch_all_events(
    base_url: Optional[str] = None,
    page_size: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch all event records from the mock API, handling pagination and retries.

    Args:
        base_url: Override API base URL (default: from config).
        page_size: Records per page (default: from config).

    Returns:
        List of raw event dicts with `source: "api"` added.

    Raises:
        APIClientError: If all retries are exhausted or a non-retryable error occurs.
    """
    settings = load_settings()
    api_cfg = settings.get("mock_api", {})

    base_url = base_url or api_cfg.get("base_url", "http://localhost:9000")
    endpoint = api_cfg.get("events_endpoint", "/api/v1/events")
    page_size = page_size or api_cfg.get("page_size", 50)
    max_retries = api_cfg.get("max_retries", 3)
    backoff_base = api_cfg.get("retry_backoff_base", 1.0)
    timeout = api_cfg.get("request_timeout", 10)

    url = f"{base_url.rstrip('/')}{endpoint}"
    all_records: List[Dict[str, Any]] = []
    page = 1

    logger.info("Starting API ingestion from %s (page_size=%d)", url, page_size)

    while True:
        data = _fetch_page(
            url=url,
            page=page,
            page_size=page_size,
            max_retries=max_retries,
            backoff_base=backoff_base,
            timeout=timeout,
        )

        results = data.get("results", [])
        all_records.extend(results)

        total = data.get("total", "?")
        has_more = data.get("has_more", False)
        logger.info(
            "  Page %d: fetched %d records (total reported: %s, has_more: %s)",
            page, len(results), total, has_more,
        )

        if not has_more:
            break
        page += 1

    # Stamp source on every record
    for record in all_records:
        record["source"] = "api"

    logger.info(
        "API ingestion complete: %d records fetched across %d page(s)",
        len(all_records), page,
    )
    return all_records


def _fetch_page(
    url: str,
    page: int,
    page_size: int,
    max_retries: int,
    backoff_base: float,
    timeout: int,
) -> Dict[str, Any]:
    """
    Fetch a single page with exponential backoff retry on transient errors.

    Returns:
        Parsed JSON response dict.

    Raises:
        APIClientError: After exhausting all retries.
    """
    params = {"page": page, "page_size": page_size}

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, params=params, timeout=timeout)

            if resp.status_code == 200:
                try:
                    return resp.json()
                except requests.exceptions.JSONDecodeError as exc:
                    raise APIClientError(
                        f"Malformed JSON response on page {page}: {exc}"
                    ) from exc

            # Retryable server errors
            if resp.status_code in (500, 502, 503, 504):
                wait = backoff_base * (2 ** (attempt - 1))
                logger.warning(
                    "  HTTP %d on page %d (attempt %d/%d). Retrying in %.1fs...",
                    resp.status_code, page, attempt, max_retries, wait,
                )
                time.sleep(wait)
                continue

            # Non-retryable client errors
            raise APIClientError(
                f"HTTP {resp.status_code} on page {page}: {resp.text}"
            )

        except requests.exceptions.Timeout:
            wait = backoff_base * (2 ** (attempt - 1))
            logger.warning(
                "  Timeout on page %d (attempt %d/%d). Retrying in %.1fs...",
                page, attempt, max_retries, wait,
            )
            time.sleep(wait)

        except requests.exceptions.ConnectionError as exc:
            wait = backoff_base * (2 ** (attempt - 1))
            logger.warning(
                "  Connection error on page %d (attempt %d/%d): %s. Retrying in %.1fs...",
                page, attempt, max_retries, exc, wait,
            )
            time.sleep(wait)

    raise APIClientError(
        f"Failed to fetch page {page} after {max_retries} attempts"
    )
