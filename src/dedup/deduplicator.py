"""
SignalWatch — Deduplication engine.

Identifies and collapses duplicate/near-duplicate event records using a
two-pass approach:

1. Exact-match pass: identical (company_name_normalized, category_normalized,
   description_normalized) → keep one, drop rest.
2. Near-duplicate pass: same normalized company + same category + description
   similarity >= threshold (via rapidfuzz token_sort_ratio).

Survivorship rule (deterministic):
  - Prefer the record with the fewest null/empty fields
  - Then prefer higher confidence
  - Then prefer 'api' over 'csv' source (API data is typically fresher)
  - Then earliest event_id as final tiebreaker

All decisions are logged to outputs/dedup_report.json for auditability.
"""

import json
import os
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from src.utils.config import get_setting, project_root
from src.utils.logger import get_logger

logger = get_logger(__name__)


def deduplicate(
    records: List[Dict[str, Any]],
    description_threshold: int = 85,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Deduplicate records in two passes: exact match then near-duplicate.

    Args:
        records: List of cleaned event dicts (must have normalized fields).
        description_threshold: Minimum rapidfuzz token_sort_ratio for
            near-duplicate descriptions. Default from config or 85.

    Returns:
        (surviving_records, dedup_report_entries) — report entries document
        each cluster's merge decision.
    """
    settings_threshold = get_setting("dedup", "description_similarity_threshold")
    if settings_threshold is not None:
        description_threshold = int(settings_threshold)

    logger.info(
        "Starting deduplication on %d records (description_threshold=%d)",
        len(records), description_threshold,
    )

    # --- Pass 1: Group by exact key ---
    exact_groups: Dict[Tuple, List[Dict[str, Any]]] = defaultdict(list)
    for record in records:
        key = _exact_key(record)
        exact_groups[key].append(record)

    # --- Pass 2: Merge near-duplicate groups ---
    merged_groups = _merge_near_duplicates(
        list(exact_groups.values()), description_threshold
    )

    # --- Survivorship: pick winner from each group ---
    survivors: List[Dict[str, Any]] = []
    report_entries: List[Dict[str, Any]] = []
    duplicates_found = 0

    for cluster_id, group in enumerate(merged_groups):
        if len(group) == 1:
            survivors.append(group[0])
            continue

        # Sort for deterministic selection
        group.sort(key=_survivorship_sort_key)
        winner = group[0]
        losers = group[1:]
        duplicates_found += len(losers)

        survivors.append(winner)

        report_entries.append({
            "cluster_id": cluster_id,
            "cluster_size": len(group),
            "survivor_event_id": winner.get("event_id"),
            "survivor_company": winner.get("company_name_normalized"),
            "survivor_source": winner.get("source"),
            "merged_records": [
                {
                    "event_id": r.get("event_id"),
                    "company_name": r.get("company_name"),
                    "source": r.get("source"),
                    "published_at": r.get("published_at"),
                    "description": (r.get("description") or "")[:80],
                }
                for r in losers
            ],
            "reason": _explain_selection(winner, losers),
        })

        logger.info(
            "  DEDUP cluster %d: kept %s (%s), merged %d duplicate(s)",
            cluster_id,
            winner.get("event_id", "?"),
            winner.get("company_name_normalized"),
            len(losers),
        )

    logger.info(
        "Deduplication complete: %d records → %d survivors (%d duplicates removed)",
        len(records), len(survivors), duplicates_found,
    )

    return survivors, report_entries


def _exact_key(record: Dict[str, Any]) -> Tuple:
    """Build the exact-match dedup key from normalized fields."""
    return (
        record.get("company_name_normalized", ""),
        record.get("category_normalized", ""),
        record.get("description_normalized", ""),
    )


def _merge_near_duplicates(
    groups: List[List[Dict[str, Any]]],
    threshold: int,
) -> List[List[Dict[str, Any]]]:
    """
    Merge groups whose descriptions are near-duplicates.

    Two groups are merged if they share the same company + category and
    their descriptions have a rapidfuzz token_sort_ratio >= threshold.
    """
    # Index groups by (company, category) for efficient comparison
    by_company_cat: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    for idx, group in enumerate(groups):
        rep = group[0]
        key = (
            rep.get("company_name_normalized", ""),
            rep.get("category_normalized", ""),
        )
        by_company_cat[key].append(idx)

    # Track which groups have been merged
    merged_into: Dict[int, int] = {}  # group_idx → canonical group_idx

    for _, group_indices in by_company_cat.items():
        if len(group_indices) < 2:
            continue

        # Compare all pairs within same (company, category)
        for i in range(len(group_indices)):
            idx_i = _find_root(group_indices[i], merged_into)
            desc_i = groups[idx_i][0].get("description_normalized", "")

            for j in range(i + 1, len(group_indices)):
                idx_j = _find_root(group_indices[j], merged_into)
                if idx_i == idx_j:
                    continue  # already merged

                desc_j = groups[idx_j][0].get("description_normalized", "")

                similarity = fuzz.token_sort_ratio(desc_i or "", desc_j or "")
                if similarity >= threshold:
                    # Merge j into i
                    groups[idx_i].extend(groups[idx_j])
                    groups[idx_j] = []  # empty the merged group
                    merged_into[idx_j] = idx_i
                    logger.debug(
                        "  Near-dup merge: similarity=%.0f%% between descriptions",
                        similarity,
                    )

    # Return non-empty groups
    return [g for g in groups if g]


def _find_root(idx: int, merged_into: Dict[int, int]) -> int:
    """Find the root group index via union-find path."""
    while idx in merged_into:
        idx = merged_into[idx]
    return idx


def _survivorship_sort_key(record: Dict[str, Any]) -> Tuple:
    """
    Sort key for survivorship selection.

    Lower values = preferred survivor:
      1. Fewer null/empty fields (more complete)
      2. Higher confidence (negated for ascending sort)
      3. 'api' before 'csv' (api=0, csv=1)
      4. Alphabetically earliest event_id (deterministic tiebreak)
    """
    null_count = sum(
        1 for k in ["event_id", "company_name", "category", "severity",
                     "confidence", "published_at", "country", "reporting_source",
                     "description"]
        if not record.get(k)
    )

    confidence = record.get("confidence_clean") or 0.0
    source_priority = 0 if record.get("source") == "api" else 1
    event_id = record.get("event_id") or "ZZZ-9999"  # missing IDs sort last

    return (null_count, -confidence, source_priority, event_id)


def _explain_selection(
    winner: Dict[str, Any],
    losers: List[Dict[str, Any]],
) -> str:
    """Generate a human-readable explanation for why the winner was selected."""
    parts = [f"Selected {winner.get('event_id', '?')} (source={winner.get('source')})"]

    winner_nulls = sum(
        1 for k in ["event_id", "company_name", "category", "severity",
                     "confidence", "published_at", "country", "reporting_source",
                     "description"]
        if not winner.get(k)
    )
    parts.append(f"completeness={9 - winner_nulls}/9 fields")

    if winner.get("confidence_clean"):
        parts.append(f"confidence={winner['confidence_clean']:.2f}")

    return "; ".join(parts)


def write_dedup_report(
    report_entries: List[Dict[str, Any]],
    output_path: Optional[str] = None,
) -> str:
    """
    Write the dedup report to a JSON file.

    Args:
        report_entries: List of cluster report dicts from deduplicate().
        output_path: Override output path (default: from config).

    Returns:
        Path to the written file.
    """
    if output_path is None:
        output_path = os.path.join(
            project_root(),
            get_setting("outputs", "dedup_report", default="outputs/dedup_report.json"),
        )

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "total_clusters": len(report_entries),
                "total_duplicates_removed": sum(
                    len(e["merged_records"]) for e in report_entries
                ),
                "clusters": report_entries,
            },
            fh,
            indent=2,
            default=str,
        )

    logger.info(
        "Wrote dedup report (%d clusters) to %s",
        len(report_entries), output_path,
    )
    return output_path
