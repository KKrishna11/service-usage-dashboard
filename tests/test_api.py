"""Tests for the API surface."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module  # noqa: E402


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def test_services_endpoint(self):
        payload = self.client.get("/api/services").get_json()
        self.assertEqual(len(payload["services"]), 8)
        self.assertEqual(len(payload["dates"]), 30)
        self.assertTrue(payload["notes"])

    def test_summary_shape(self):
        payload = self.client.get("/api/summary?days=7").get_json()
        self.assertEqual(payload["days"], 7)
        self.assertEqual(len(payload["per_service"]), 8)
        self.assertIn("error_rate_pct", payload["overall"])
        self.assertIn("cost_usd", payload["overall"])

    def test_service_filter_reduces_to_one_row(self):
        payload = self.client.get("/api/summary?days=30&service=payments-api").get_json()
        self.assertEqual(len(payload["per_service"]), 1)
        self.assertEqual(payload["per_service"][0]["service"], "payments-api")

    def test_unknown_service_returns_empty_not_an_error(self):
        response = self.client.get("/api/summary?service=does-not-exist")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["per_service"], [])

    def test_bad_days_argument_falls_back(self):
        payload = self.client.get("/api/summary?days=banana").get_json()
        self.assertEqual(payload["days"], 7)

    def test_daily_series_is_ordered(self):
        series = self.client.get("/api/daily?days=30").get_json()["series"]
        self.assertEqual(len(series), 30)
        self.assertEqual(series, sorted(series, key=lambda d: d["date"]))

    def test_page_renders(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Service health", response.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
