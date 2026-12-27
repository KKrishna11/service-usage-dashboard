"""Load and clean the service usage export.

The export has three rough edges, all handled here rather than in the page:

1. Service names are not consistent: "Payments-API" and "payments-api" are the
   same service. Names are normalised to lower case, trimmed, with inner
   whitespace collapsed, so eight services appear instead of nine.
2. There are duplicate rows. One pair is an exact duplicate and is dropped. One
   pair disagrees (same day, same service, different volumes); those are NOT
   summed, because summing double-counts traffic. The row consistent with that
   service's own history is kept and the other is quarantined and reported.
3. Two rows have a null p95. They are kept for traffic and cost, and excluded
   from latency averages rather than treated as zero.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, Iterable, List, Optional

VOLUME_OUTLIER_FACTOR = 3.0


def normalise_service(name: str) -> str:
    return " ".join(str(name).strip().lower().split())


@dataclass
class Dataset:
    rows: List[Dict[str, Any]]
    notes: List[str] = field(default_factory=list)

    @property
    def services(self) -> List[str]:
        return sorted({row["service"] for row in self.rows})

    @property
    def dates(self) -> List[str]:
        return sorted({row["date"] for row in self.rows})

    def for_service(self, service: Optional[str]) -> List[Dict[str, Any]]:
        if not service:
            return list(self.rows)
        wanted = normalise_service(service)
        return [row for row in self.rows if row["service"] == wanted]


def _row_key(row: Dict[str, Any]) -> tuple:
    return (
        row["date"],
        row["service"],
        row["region"],
        row["requests"],
        row["errors"],
        row["p95_ms"],
        round(float(row["cost_usd"]), 4),
    )


def _median_volume_by_service(rows: Iterable[Dict[str, Any]]) -> Dict[str, float]:
    buckets: Dict[str, List[int]] = {}
    for row in rows:
        buckets.setdefault(row["service"], []).append(int(row["requests"]))
    return {name: statistics.median(values) for name, values in buckets.items() if values}


def load(path: str) -> Dataset:
    with open(path, "r", encoding="utf-8") as handle:
        raw = json.load(handle)

    notes: List[str] = []
    cleaned: List[Dict[str, Any]] = []
    seen = set()

    for item in raw:
        row = {
            "date": str(item["date"]),
            "service": normalise_service(item["service"]),
            "region": str(item["region"]).strip(),
            "requests": int(item["requests"]),
            "errors": int(item["errors"]),
            "p95_ms": None if item.get("p95_ms") is None else int(item["p95_ms"]),
            "cost_usd": float(item["cost_usd"]),
        }
        key = _row_key(row)
        if key in seen:
            notes.append(f"Dropped an exact duplicate row: {row['date']} {row['service']} ({row['region']}).")
            continue
        seen.add(key)
        cleaned.append(row)

    renamed = {
        str(item["service"]).strip()
        for item in raw
        if str(item["service"]).strip() != normalise_service(item["service"])
    }
    if renamed:
        notes.append(
            "Merged inconsistent service names: " + ", ".join(sorted(renamed))
            + " were folded into their lower-case form."
        )

    # Conflicting rows for the same day and service: keep the plausible one.
    medians = _median_volume_by_service(cleaned)
    kept: List[Dict[str, Any]] = []
    by_key: Dict[tuple, List[Dict[str, Any]]] = {}
    for row in cleaned:
        by_key.setdefault((row["date"], row["service"]), []).append(row)

    for key, group in by_key.items():
        if len(group) == 1:
            kept.append(group[0])
            continue
        median = medians.get(key[1], 0) or 0
        plausible = [r for r in group if median == 0 or r["requests"] <= median * VOLUME_OUTLIER_FACTOR]
        chosen = plausible[0] if plausible else group[0]
        for row in group:
            if row is chosen:
                continue
            notes.append(
                f"Quarantined a conflicting row for {row['date']} {row['service']}: "
                f"{row['requests']} requests against a typical {int(median)} for that service. "
                "Not summed, to avoid double-counting traffic."
            )
        kept.append(chosen)

    null_p95 = [r for r in kept if r["p95_ms"] is None]
    if null_p95:
        notes.append(
            f"{len(null_p95)} row(s) have no p95 latency and are excluded from latency averages "
            "while still counting for traffic and cost."
        )

    kept.sort(key=lambda r: (r["date"], r["service"]))
    return Dataset(rows=kept, notes=notes)


def error_rate(row: Dict[str, Any]) -> Optional[float]:
    requests = row["requests"]
    if not requests:
        return None
    return row["errors"] / requests * 100.0


def summarise(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    requests = sum(r["requests"] for r in rows)
    errors = sum(r["errors"] for r in rows)
    cost = sum(r["cost_usd"] for r in rows)
    latencies = [r["p95_ms"] for r in rows if r["p95_ms"] is not None]
    return {
        "requests": requests,
        "errors": errors,
        "error_rate_pct": round(errors / requests * 100.0, 3) if requests else None,
        "cost_usd": round(cost, 2),
        "p95_ms_median": statistics.median(latencies) if latencies else None,
        "p95_samples": len(latencies),
        "days": len({r["date"] for r in rows}),
    }


def daily_series(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    buckets: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        bucket = buckets.setdefault(
            row["date"],
            {"date": row["date"], "requests": 0, "errors": 0, "cost_usd": 0.0, "latencies": []},
        )
        bucket["requests"] += row["requests"]
        bucket["errors"] += row["errors"]
        bucket["cost_usd"] += row["cost_usd"]
        if row["p95_ms"] is not None:
            bucket["latencies"].append(row["p95_ms"])

    series = []
    for day in sorted(buckets):
        bucket = buckets[day]
        series.append({
            "date": day,
            "requests": bucket["requests"],
            "errors": bucket["errors"],
            "error_rate_pct": round(bucket["errors"] / bucket["requests"] * 100.0, 3) if bucket["requests"] else None,
            "cost_usd": round(bucket["cost_usd"], 2),
            "p95_ms_median": statistics.median(bucket["latencies"]) if bucket["latencies"] else None,
        })
    return series


def window(rows: List[Dict[str, Any]], days: int) -> List[Dict[str, Any]]:
    """The last `days` calendar days present in the data."""
    if not rows:
        return []
    all_dates = sorted({r["date"] for r in rows})
    keep = set(all_dates[-days:])
    return [r for r in rows if r["date"] in keep]
