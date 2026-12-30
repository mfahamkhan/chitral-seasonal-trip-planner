"""API smoke tests. Run with: python -m unittest discover -s tests -v"""
import json
import re
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from api.index import app


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.payload = {
            "origin_id": "chitral",
            "destination_id": "kalash_bumburet",
            "travel_date": "2027-07-15",
            "vehicle": "4x4",
            "road_status": "open",
            "weather_mode": "sample",
            "days": 3,
            "interests": ["nature"],
            "note": "",
        }

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_destinations(self):
        response = self.client.get("/api/destinations")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["destinations"])
        self.assertTrue(response.json()["origins"])

    def test_assessment_is_deterministic(self):
        first = self.client.post("/api/assess", json=self.payload)
        second = self.client.post("/api/assess", json=self.payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["risk"]["score"], second.json()["risk"]["score"])
        self.assertEqual(first.json()["risk"]["category"], "Low")

    def test_closed_road_blocks_trip(self):
        payload = {**self.payload, "road_status": "closed"}
        response = self.client.post("/api/assess", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["risk"]["travel_allowed"])
        self.assertEqual(response.json()["risk"]["score"], 100)

    def test_itinerary_fallback_or_safety_response(self):
        response = self.client.post("/api/itinerary", json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("text", response.json()["itinerary"])

    def test_unknown_destination_is_rejected(self):
        payload = {**self.payload, "destination_id": "not-a-destination"}
        response = self.client.post("/api/assess", json=payload)
        self.assertEqual(response.status_code, 400)

    def test_invalid_vehicle_is_rejected(self):
        payload = {**self.payload, "vehicle": "tractor"}
        response = self.client.post("/api/assess", json=payload)
        self.assertEqual(response.status_code, 422)

    def test_non_finite_weather_is_rejected_not_crashed(self):
        for value in (float("nan"), float("inf")):
            body = json.dumps({**self.payload, "weather_mode": "manual", "temperature_c": value})
            response = self.client.post("/api/assess", content=body,
                                        headers={"Content-Type": "application/json"})
            self.assertEqual(response.status_code, 422)

    def test_page_asset_references_resolve(self):
        page = self.client.get("/").text
        for path in re.findall(r'(?:href|src)="(/assets/[^"]+)"', page):
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_frontend_is_served(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Chitral Trip Planner", response.text)

    def test_frontend_assets_are_served(self):
        css = self.client.get("/assets/style.css")
        js = self.client.get("/assets/script.js")
        self.assertEqual(css.status_code, 200)
        self.assertIn("text/css", css.headers.get("content-type", ""))
        self.assertEqual(js.status_code, 200)
        self.assertIn("javascript", js.headers.get("content-type", ""))


if __name__ == "__main__":
    unittest.main()
