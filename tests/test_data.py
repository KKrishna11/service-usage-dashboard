"""Tests for the data handling. Run: python -m unittest discover -s tests"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import data_loader  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL = os.path.join(HERE, "data", "service-usage.json")


def write_temp(rows):
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(rows, handle)
    handle.close()
    return handle.name


class NormalisationTests(unittest.TestCase):
    def test_service_names_are_case_insensitive(self):
        self.assertEqual(data_loader.normalise_service("Payments-API"), "payments-api")
        self.assertEqual(data_loader.normalise_service("  search  "), "search")

    def test_two_casings_become_one_service(self):
        path = write_temp([
            {"date": "2026-10-01", "service": "payments-api", "region": "ap-south-1",
             "requests": 100, "errors": 1, "p95_ms": 10, "cost_usd": 1.0},
            {"date": "2026-10-02", "service": "Payments-API", "region": "ap-south-1",
             "requests": 100, "errors": 1, "p95_ms": 10, "cost_usd": 1.0},
        ])
        dataset = data_loader.load(path)
        self.assertEqual(dataset.services, ["payments-api"])
        os.unlink(path)


class DuplicateTests(unittest.TestCase):
    def test_exact_duplicate_is_dropped(self):
        row = {"date": "2026-10-01", "service": "search", "region": "ap-south-1",
               "requests": 100, "errors": 5, "p95_ms": 20, "cost_usd": 2.5}
        path = write_temp([row, dict(row)])
        dataset = data_loader.load(path)
        self.assertEqual(len(dataset.rows), 1)
        self.assertTrue(any("exact duplicate" in note for note in dataset.notes))
        os.unlink(path)

    def test_conflicting_duplicate_is_not_summed(self):
        path = write_temp([
            {"date": "2026-10-01", "service": "payments-api", "region": "ap-south-1",
             "requests": 100000, "errors": 100, "p95_ms": 90, "cost_usd": 10.0},
            {"date": "2026-10-02", "service": "payments-api", "region": "ap-south-1",
             "requests": 100000, "errors": 100, "p95_ms": 90, "cost_usd": 10.0},
            {"date": "2026-10-03", "service": "payments-api", "region": "ap-south-1",
             "requests": 100000, "errors": 100, "p95_ms": 90, "cost_usd": 10.0},
            # same day, wildly different volume: must not be added to the total
            {"date": "2026-10-03", "service": "Payments-API", "region": "ap-south-1",
             "requests": 900000, "errors": 200, "p95_ms": 40, "cost_usd": 99.0},
        ])
        dataset = data_loader.load(path)
        total = sum(r["requests"] for r in dataset.rows)
        self.assertEqual(total, 300000, "the outlier row must be quarantined, not summed")
        self.assertTrue(any("Quarantined" in note for note in dataset.notes))
        os.unlink(path)


class NullTests(unittest.TestCase):
    def test_null_latency_is_excluded_from_the_median_not_treated_as_zero(self):
        path = write_temp([
            {"date": "2026-10-01", "service": "search", "region": "ap-south-1",
             "requests": 100, "errors": 1, "p95_ms": 100, "cost_usd": 1.0},
            {"date": "2026-10-02", "service": "search", "region": "ap-south-1",
             "requests": 100, "errors": 1, "p95_ms": 300, "cost_usd": 1.0},
            {"date": "2026-10-03", "service": "search", "region": "ap-south-1",
             "requests": 100, "errors": 1, "p95_ms": None, "cost_usd": 1.0},
        ])
        dataset = data_loader.load(path)
        stats = data_loader.summarise(dataset.rows)
        self.assertEqual(stats["p95_ms_median"], 200)
        self.assertEqual(stats["p95_samples"], 2)
        self.assertEqual(stats["requests"], 300, "traffic still counts for the null-latency row")
        os.unlink(path)


class RealDatasetTests(unittest.TestCase):
    def setUp(self):
        self.dataset = data_loader.load(REAL)

    def test_real_export_has_eight_services_and_thirty_days(self):
        self.assertEqual(len(self.dataset.services), 8)
        self.assertEqual(len(self.dataset.dates), 30)

    def test_real_export_has_no_duplicate_day_service_pairs(self):
        pairs = [(r["date"], r["service"]) for r in self.dataset.rows]
        self.assertEqual(len(pairs), len(set(pairs)))

    def test_error_rate_maths(self):
        row = {"requests": 1000, "errors": 25}
        self.assertEqual(data_loader.error_rate(row), 2.5)
        self.assertIsNone(data_loader.error_rate({"requests": 0, "errors": 1}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
