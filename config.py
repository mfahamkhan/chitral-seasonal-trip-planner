"""Central configuration: every scoring weight, threshold and buffer rule lives here.

The weights are hand-chosen project heuristics, NOT calibrated against accident
or road-closure data. Change them here; no other module hard-codes them.
"""
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "chitral_destinations.json"

DISCLAIMER = (
    "Mountain weather and road conditions in Chitral can change rapidly. Risk assessments "
    "and travel buffers are indicative only and do not guarantee safe passage. Always verify "
    "current weather, road accessibility, and official local advisories before departure. "
    "Never attempt to travel on officially closed or unsafe routes."
)

VEHICLES = ["car", "4x4", "motorcycle"]
ROAD_STATUSES = ["unknown", "open", "restricted", "closed"]

# ---------------------------------------------------------------- season
SEASON_BY_MONTH = {
    12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
    6: "summer", 7: "summer", 8: "summer", 9: "summer", 10: "autumn", 11: "autumn",
}
# March is treated like winter for scoring because high routes are usually still snowbound.
SEASON_POINTS = {
    12: 15, 1: 15, 2: 15, 3: 15, 4: 8, 5: 8,
    6: 0, 7: 0, 8: 0, 9: 0, 10: 8, 11: 8,
}

# ---------------------------------------------------------------- terrain and access
# (minimum elevation in metres, points), checked from the top down.
ELEVATION_POINTS = [(3500, 15), (3000, 12), (2500, 8), (2000, 4), (0, 0)]
UNKNOWN_ELEVATION_M = 3500  # conservative assumption
HIGH_ELEVATION_M = 3000

ACCESS_POINTS = {"open": 0, "limited": 10, "typically_closed": 30}
UNKNOWN_ACCESS = "limited"

ROAD_POINTS = {"open": 0, "unknown": 15, "restricted": 20, "closed": 100}

# ---------------------------------------------------------------- weather
# Rules are (threshold, points, label), most severe first.
SNOW_RULES = [(15, 25, "heavy snowfall"), (5, 15, "moderate snowfall"), (0.1, 8, "light snowfall")]
RAIN_RULES = [(50, 15, "very heavy rain"), (20, 10, "heavy rain"), (5, 4, "moderate rain")]
# Visibility and temperature match values BELOW the threshold.
VISIBILITY_RULES = [(0.2, 15, "near-zero visibility"), (1, 10, "very poor visibility"),
                    (5, 4, "reduced visibility")]
TEMPERATURE_RULES = [(-10, 10, "severe cold"), (0.1, 5, "freezing")]
MISSING_WEATHER_POINTS = {"snowfall_cm": 8, "rainfall_mm": 5, "visibility_km": 6, "temperature_c": 4}
WEATHER_CAP = 35
FALLBACK_WEATHER_POINTS = 10  # live data was requested but sample data had to be used

# ---------------------------------------------------------------- vehicle
VEHICLE_BASE_POINTS = {"4x4": 0, "car": 3, "motorcycle": 10}
VEHICLE_ADVERSE_POINTS = {"4x4": 0, "car": 7, "motorcycle": 12}  # snow, bad road or high pass
NEEDS_4X4_POINTS = 12

# ---------------------------------------------------------------- categories and floors
# (upper score bound inclusive, category)
CATEGORIES = [(24, "Low"), (49, "Moderate"), (74, "High"), (100, "Very High")]
# A score can never be below these values when the condition applies.
FLOORS = {
    "road_unknown": 25,
    "road_restricted": 50,
    "typically_closed": 50,
    "motorcycle_in_snow": 75,
}

# ---------------------------------------------------------------- travel buffers
# extra hours = max(min_hours, fraction * one-way driving hours); days are added on top.
BUFFER_RULES = {
    "Low": {"min_hours": 1.0, "fraction": 0.10, "days": 0},
    "Moderate": {"min_hours": 2.0, "fraction": 0.25, "days": 0},
    "High": {"min_hours": 4.0, "fraction": 0.50, "days": 1},
    "Very High": {"min_hours": 6.0, "fraction": 0.75, "days": 2},
}
MAX_DRIVING_HOURS_PER_DAY = 8
DAY_TRIP_MAX_DRIVING_HOURS = 6  # round trip, buffer included

# ---------------------------------------------------------------- weather service
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_CUSTOMER_URL = "https://customer-api.open-meteo.com/v1/forecast"  # only with a paid key
WEATHER_TIMEOUT_S = 8
FORECAST_DAYS = 16
LLM_TIMEOUT_S = 45

# SIMULATED values for demonstrations. These are not observations or climate statistics.
SAMPLE_WEATHER = {
    "summer": {"temperature_c": 24, "snowfall_cm": 0, "rainfall_mm": 0, "visibility_km": 20},
    "spring": {"temperature_c": 12, "snowfall_cm": 0, "rainfall_mm": 8, "visibility_km": 10},
    "autumn": {"temperature_c": 9, "snowfall_cm": 0, "rainfall_mm": 2, "visibility_km": 15},
    "winter": {"temperature_c": -6, "snowfall_cm": 12, "rainfall_mm": 0, "visibility_km": 2},
}
