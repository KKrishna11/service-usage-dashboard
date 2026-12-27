# Service usage dashboard

A small API and one page for an operations lead who has thirty days of usage data for eight services and ten minutes each morning. Built for the SafeAI full-stack take-home.

## Run it

```
python3 -m pip install -r requirements.txt
python3 app.py
```

Then open http://127.0.0.1:5000. One command starts it; the data is read from `data/service-usage.json` on startup.

```
python3 -m unittest discover -s tests -v     # 15 tests
```

## What the page answers

Three numbers across the top, then one callout, one chart and the table.

1. **Error rate on the latest day**, with the counts behind it, so the first question ("is anything on fire right now") has an answer without scrolling.
2. **Error rate over the window**, and which service is worst, so a bad average is not averaged away.
3. **Spend in the window**, because cost is the other thing an ops lead is asked about.

The callout names the service getting worse and by how much: it compares each service's error rate over the last three days with the seven days before, and reports the biggest rise. With this data that is **search, 1.74% to 3.10%, a 1.36 point rise on 772,842 requests** in the last three days, which is the one thing on the page I would act on this morning.

Below that: error rate per day as bars (red at 1% or worse, amber 0.5% to 1%), a service filter, a 7/14/30 day window, a search box, and a table of every service with requests, errors, error rate, median p95 and cost.

## The data had rough edges

Four of them, all handled in `data_loader.py` and reported on the page rather than silently fixed:

1. **Inconsistent service names.** `Payments-API` and `payments-api` are the same service. Names are lower-cased and trimmed, so the page shows eight services, not nine.
2. **An exact duplicate row** (2026-10-12, payments-api) is dropped.
3. **A conflicting duplicate** (2026-10-19, payments-api) is not summed. One row says 95,398 requests and the other 588,035, against a typical 90,260 for that service. Summing would have double-counted traffic and invented a spike; the row consistent with the service's own history is kept and the other is quarantined and named on the page. The rule is three times the service's median daily volume.
4. **Two rows have no p95.** They still count for traffic and cost, and are excluded from latency averages rather than treated as zero, which would have flattered the latency number.

## A decision I tested

**Expected.** I assumed the export was one row per service per day, so the 241 rows would be 240 real days plus noise.

**Observed.** A test that compares the row count with the number of distinct (date, service) pairs showed two collisions, and printing them showed they were not the same problem: one was an exact duplicate, the other disagreed by six times the volume. My first instinct, to aggregate duplicates by summing, would have added 588,035 phantom requests to payments-api and produced a fake traffic spike on a day when nothing happened.

**Decided.** Exact duplicates are dropped; conflicting rows are quarantined by a volume rule and named in the output. `tests/test_data.py::DuplicateTests::test_conflicting_duplicate_is_not_summed` builds exactly that case and asserts the total stays at 300,000 rather than 1,200,000. Rerun it with `python3 -m unittest tests.test_data -v`.

## Limitation

The page reads the export once at startup into memory; there is no database and no ingest path, so a new day's file needs a restart. For thirty days and eight services that is the right trade, and it is what "one command to run it" buys. A real deployment would load the file into SQLite on boot and keep the same queries behind the same API.

Two smaller ones: the "getting worse" callout compares fixed windows (three days against the previous seven) rather than looking for a change point, and it only looks at error rate, not latency or cost.

## What I would change with more time

Put the data in SQLite behind the same API, and add a per-service sparkline in the table so a rising service is visible without changing the filter. After that, alert thresholds per service, since a 1% error rate means something different for payments-api than for media-resize.

## API

```
GET /api/summary?days=30&service=payments-api
    overall, latest_day, per_service[], getting_worse, notes[]
GET /api/daily?days=30&service=search
    series[] one row per day
GET /api/services
    services[], dates[], notes[]
```

`days` is clamped to 1-90 and falls back to 7 when it is not a number. An unknown service returns an empty `per_service` list rather than an error.

## Layout

```
app.py              Flask app: API routes and the page
data_loader.py      loading, normalisation, duplicate handling, summaries
templates/index.html
static/app.js       fetch + render, no build step
static/style.css
tests/test_data.py  9 tests: names, duplicates, nulls, the real export
tests/test_api.py   6 tests: endpoints, filters, bad input
data/service-usage.json
```
