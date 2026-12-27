"""Service health dashboard: a small API plus one page an ops lead can act on.

Run:  python app.py      (then open http://127.0.0.1:5000)

API
  GET /api/summary?days=7&service=payments-api
      headline numbers, per-service rows, the service getting worse, data notes
  GET /api/daily?days=30&service=search
      one row per day for the chart
  GET /api/services
      the eight service names and the date range in the export
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from flask import Flask, jsonify, render_template, request

import data_loader

DATA_PATH = os.environ.get(
    "USAGE_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "service-usage.json")
)
DATASET = data_loader.load(DATA_PATH)

app = Flask(__name__)


def _days_arg(default: int = 7) -> int:
    try:
        days = int(request.args.get("days", default))
    except (TypeError, ValueError):
        days = default
    return max(1, min(days, 90))


def _service_arg() -> Optional[str]:
    service = request.args.get("service", "").strip()
    if not service or service.lower() == "all":
        return None
    return data_loader.normalise_service(service)


def _per_service(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    names = sorted({row["service"] for row in rows})
    out = []
    for name in names:
        subset = [r for r in rows if r["service"] == name]
        stats = data_loader.summarise(subset)
        stats["service"] = name
        out.append(stats)
    out.sort(key=lambda s: (s["error_rate_pct"] or 0), reverse=True)
    return out


def _trend(rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The service whose error rate has risen most, comparing the last 3 days
    with the 7 days before that. Needs both windows to say anything useful."""
    dates = sorted({r["date"] for r in rows})
    if len(dates) < 10:
        return None
    recent_days = set(dates[-3:])
    prior_days = set(dates[-10:-3])

    def rate(subset: List[Dict[str, Any]]) -> Optional[float]:
        req = sum(r["requests"] for r in subset)
        err = sum(r["errors"] for r in subset)
        return (err / req * 100.0) if req else None

    best: Optional[Dict[str, Any]] = None
    for name in sorted({r["service"] for r in rows}):
        service_rows = [r for r in rows if r["service"] == name]
        now = rate([r for r in service_rows if r["date"] in recent_days])
        before = rate([r for r in service_rows if r["date"] in prior_days])
        if now is None or before is None:
            continue
        change = now - before
        candidate = {
            "service": name,
            "error_rate_now_pct": round(now, 3),
            "error_rate_before_pct": round(before, 3),
            "change_pct_points": round(change, 3),
            "requests_now": sum(r["requests"] for r in service_rows if r["date"] in recent_days),
        }
        if best is None or change > best["change_pct_points"]:
            best = candidate
    return best


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/services")
def services():
    return jsonify({
        "services": DATASET.services,
        "dates": DATASET.dates,
        "notes": DATASET.notes,
    })


@app.get("/api/summary")
def summary():
    days = _days_arg()
    service = _service_arg()
    rows = data_loader.window(DATASET.for_service(service), days)
    overall = data_loader.summarise(rows)

    yesterday = rows[-1]["date"] if rows else None
    today_rows = [r for r in rows if r["date"] == yesterday]
    today = data_loader.summarise(today_rows) if today_rows else None

    return jsonify({
        "days": days,
        "service": service or "all",
        "window": {"from": rows[0]["date"] if rows else None, "to": yesterday},
        "overall": overall,
        "latest_day": today,
        "per_service": _per_service(rows),
        "getting_worse": _trend(data_loader.window(DATASET.for_service(service), max(days, 10))),
        "notes": DATASET.notes,
    })


@app.get("/api/daily")
def daily():
    days = _days_arg(30)
    service = _service_arg()
    rows = data_loader.window(DATASET.for_service(service), days)
    return jsonify({"days": days, "service": service or "all",
                    "series": data_loader.daily_series(rows)})


if __name__ == "__main__":
    print(f"Loaded {len(DATASET.rows)} rows across {len(DATASET.services)} services "
          f"({DATASET.dates[0]} to {DATASET.dates[-1]})")
    app.run(host="127.0.0.1", port=5000, debug=False)
