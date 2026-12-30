"""Offline, reproducible scenarios.

Run all tests:   python -m unittest discover -s tests -v
Demo printout:   python tests/test_scenarios.py
"""
import os
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests

from engine.buffer_calculator import calculate_buffer
from engine.risk_engine import RiskInput, assess, build_risk_input
from services.itinerary_service import generate_itinerary, trip_hours
from services.weather_service import get_weather, sample_weather
from utils.data_loader import get_by_id, load_data

DATA = load_data()
ORIGIN = get_by_id(DATA["origins"], "chitral")

# name: (origin, destination, month, road, vehicle, weather)
SCENARIOS = {
    "A: summer, Kalash, 4x4, open road":
        ("chitral", "kalash_bumburet", 7, "open", "4x4", sample_weather(7)),
    "B: winter, Shandur, car, restricted road":
        ("chitral", "shandur", 1, "restricted", "car", sample_weather(1)),
}


def run(origin_id, destination_id, month, road, vehicle, weather, days=3):
    origin = get_by_id(DATA["origins"], origin_id)
    destination = get_by_id(DATA["destinations"], destination_id)
    result = assess(build_risk_input(origin, destination, month, road, vehicle, weather))
    buffer = calculate_buffer(result, trip_hours(origin, destination))
    itinerary = generate_itinerary(origin, destination, DATA["destinations"], month,
                                   vehicle, days, result, buffer)
    return result, buffer, itinerary


class OfflineTest(unittest.TestCase):
    def setUp(self):
        # Ignore any real API settings so tests never touch the network.
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "WEATHER_"))}
        patcher = patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)


class ScenarioTests(OfflineTest):
    def test_a_low_risk_summer(self):
        result, buffer, itinerary = run(*SCENARIOS["A: summer, Kalash, 4x4, open road"])
        self.assertEqual((result.score, result.category), (4, "Low"))
        self.assertEqual((buffer["hours"], buffer["days"]), (1.0, 0))
        self.assertTrue(result.travel_allowed)
        self.assertIn("Day 1", itinerary["text"])

    def test_b_high_risk_winter(self):
        result, buffer, itinerary = run(*SCENARIOS["B: winter, Shandur, car, restricted road"])
        self.assertEqual((result.score, result.category), (100, "Very High"))
        self.assertFalse(result.travel_allowed)
        self.assertFalse(buffer["applicable"])
        self.assertEqual(itinerary["source"], "Safety rule")

    def test_winter_trip_that_is_high_but_still_possible(self):
        weather = sample_weather(1) | {"snowfall_cm": 0, "temperature_c": -3, "visibility_km": 8}
        result, buffer, itinerary = run("chitral", "kalash_bumburet", 1, "restricted", "4x4", weather)
        # season 15 + elevation 4 + access 10 + road 20 + freezing 5
        self.assertEqual((result.score, result.category), (54, "High"))
        self.assertEqual((buffer["hours"], buffer["days"]), (4.0, 1))
        self.assertIn("Spare buffer day", itinerary["text"])

    def test_scores_are_reproducible_and_explained(self):
        for scenario in SCENARIOS.values():
            first, second = run(*scenario)[0], run(*scenario)[0]
            self.assertEqual(first, second)
            self.assertEqual(sum(points for _, points, _ in first.factors), first.score)


class SafetyTests(OfflineTest):
    def test_closed_road_is_always_prohibited(self):
        result, buffer, itinerary = run("chitral", "chitral_town", 7, "closed", "4x4", sample_weather(7))
        self.assertEqual(result.score, 100)
        self.assertFalse(result.travel_allowed)
        self.assertIn("PROHIBITED", result.suitability)
        self.assertIsNone(buffer["hours"])
        self.assertNotIn("Day 1", itinerary["text"])

    def test_unknown_road_is_never_low(self):
        result = run("chitral", "kalash_bumburet", 7, "unknown", "4x4", sample_weather(7))[0]
        self.assertEqual((result.score, result.category), (25, "Moderate"))

    def test_missing_inputs_are_conservative(self):
        result = assess(RiskInput(None, None, None, None, None))
        self.assertEqual(result.category, "Very High")
        self.assertFalse(result.travel_allowed)
        self.assertTrue(any("not available" in why for _, _, why in result.factors))

    def test_missing_weather_scores_higher_than_good_weather(self):
        good = run("chitral", "kalash_bumburet", 7, "open", "4x4", sample_weather(7))[0]
        missing = run("chitral", "kalash_bumburet", 7, "open", "4x4", {})[0]
        self.assertGreater(missing.score, good.score)

    def test_gilgit_start_in_winter_depends_on_shandur(self):
        result = run("gilgit", "chitral_town", 1, "open", "4x4", sample_weather(1))[0]
        self.assertFalse(result.travel_allowed)


class WeatherTests(OfflineTest):
    today = date(2026, 1, 10)

    @patch("services.weather_service.requests.get", side_effect=requests.Timeout)
    def test_api_failure_falls_back_with_label(self, _):
        weather = get_weather(35.7, 71.7, self.today, today=self.today)
        self.assertFalse(weather["is_live"])
        self.assertTrue(weather["is_fallback"])
        self.assertIn("SAMPLE DATA", weather["source"])
        self.assertIn("Timeout", weather["status"])

    @patch("services.weather_service.requests.get")
    def test_date_outside_forecast_window_makes_no_request(self, get):
        weather = get_weather(35.7, 71.7, date(2026, 6, 1), today=self.today)
        self.assertTrue(weather["is_fallback"])
        get.assert_not_called()

    @patch("services.weather_service.requests.get")
    def test_live_forecast_is_parsed_and_labelled(self, get):
        get.return_value.json.return_value = {"hourly": {
            "temperature_2m": [-4, 1], "snowfall": [1.5, 2.0], "rain": [0, 1],
            "showers": [0, 0], "visibility": [800, 12000]}}
        weather = get_weather(35.7, 71.7, self.today, today=self.today)
        self.assertTrue(weather["is_live"])
        self.assertEqual((weather["temperature_c"], weather["snowfall_cm"], weather["visibility_km"]),
                         (-4, 3.5, 0.8))
        self.assertEqual(get.call_args.kwargs["timeout"], 8)


class ItineraryTests(OfflineTest):
    scenario = SCENARIOS["A: summer, Kalash, 4x4, open road"]

    def llm(self, reply):
        os.environ.update(LLM_API_URL="http://llm.invalid", LLM_MODEL="test")
        with patch("services.itinerary_service.requests.post") as post:
            post.return_value.json.return_value = {"choices": [{"message": {"content": reply}}]}
            return run(*self.scenario, days=1), post

    def test_template_uses_only_dataset_activities(self):
        itinerary = run(*self.scenario)[2]
        kalash = get_by_id(DATA["destinations"], "kalash_bumburet")
        for activity in kalash["activities"]:
            self.assertIn(activity["text"], itinerary["text"])
        for other in DATA["destinations"]:
            if other["id"] not in ("kalash_bumburet", "chitral_town"):
                self.assertNotIn(other["name"], itinerary["text"])

    def test_grounded_llm_reply_is_accepted_and_context_is_complete(self):
        (_, _, itinerary), post = self.llm("Day 1: Enjoy Kalash Valley (Bumburet).")
        self.assertEqual(itinerary["source"], "AI-generated from the local dataset")
        context = post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertIn("4/100, Low", context)

    def test_invented_place_or_number_is_rejected(self):
        for reply in ("Day 1: Drive to Shandur Pass.", "Day 1: A hotel 7 km away.",
                      "Day 1: Risk is 90/100."):
            itinerary = self.llm(reply)[0][2]
            self.assertIn("grounding check", itinerary["source"], reply)

    def test_llm_failure_uses_template(self):
        os.environ.update(LLM_API_URL="http://llm.invalid", LLM_MODEL="test")
        with patch("services.itinerary_service.requests.post", side_effect=requests.ConnectionError):
            itinerary = run(*self.scenario)[2]
        self.assertIn("Template fallback", itinerary["source"])
        self.assertIn("Day 1", itinerary["text"])


if __name__ == "__main__":
    for key in [k for k in os.environ if k.startswith("LLM_")]:
        del os.environ[key]
    for name, scenario in SCENARIOS.items():
        result, buffer, itinerary = run(*scenario)
        print(f"\n=== Scenario {name} (SIMULATED weather) ===")
        print(f"Score {result.score}/100 ({result.category}). {result.suitability}")
        print(f"Buffer: {buffer['text']}")
        for factor, points, why in result.factors:
            print(f"  {points:+4d}  {factor}: {why}")
        print(itinerary["text"])
