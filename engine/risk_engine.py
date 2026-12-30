"""Deterministic, rule-based risk scoring. No network, no LLM, no randomness."""
from dataclasses import dataclass

import config


@dataclass
class RiskInput:
    month: int | None
    elevation_m: float | None          # destination
    seasonal_access: str | None        # open | limited | typically_closed
    road_status: str | None            # open | restricted | closed | unknown
    vehicle: str | None                # car | 4x4 | motorcycle
    temperature_c: float | None = None
    snowfall_cm: float | None = None   # 24-hour total
    rainfall_mm: float | None = None   # 24-hour total
    visibility_km: float | None = None
    pass_elevation_m: float | None = None  # highest pass on the route, if any
    requires_4x4: bool = False
    weather_is_fallback: bool = False


@dataclass
class RiskResult:
    score: int
    category: str
    suitability: str
    travel_allowed: bool       # False = do not produce a travel plan
    factors: list              # [(factor, points, explanation)]
    recommendations: list


def build_risk_input(origin, destination, month, road_status, vehicle, weather):
    """Combine dataset records and weather. The worse of destination and gateway access wins."""
    statuses = [destination["access"].get(str(month), config.UNKNOWN_ACCESS)]
    if origin["gateway_access"]:
        statuses.append(origin["gateway_access"].get(str(month), config.UNKNOWN_ACCESS))
    return RiskInput(
        month=month,
        elevation_m=destination["elevation_m"],
        pass_elevation_m=origin["gateway_elevation_m"],
        seasonal_access=max(statuses, key=lambda s: config.ACCESS_POINTS[s]),
        road_status=road_status,
        vehicle=vehicle,
        temperature_c=weather.get("temperature_c"),
        snowfall_cm=weather.get("snowfall_cm"),
        rainfall_mm=weather.get("rainfall_mm"),
        visibility_km=weather.get("visibility_km"),
        requires_4x4=destination["requires_4x4"] or origin["gateway_requires_4x4"],
        weather_is_fallback=weather.get("is_fallback", False),
    )


def _match(value, rules, below=False):
    for threshold, points, label in rules:
        if (value < threshold) if below else (value >= threshold):
            return points, label
    return 0, None


def _weather_factors(data):
    checks = [
        ("temperature_c", "Temperature", config.TEMPERATURE_RULES, True, "°C"),
        ("snowfall_cm", "Snowfall", config.SNOW_RULES, False, " cm"),
        ("rainfall_mm", "Rainfall", config.RAIN_RULES, False, " mm"),
        ("visibility_km", "Visibility", config.VISIBILITY_RULES, True, " km"),
    ]
    factors = []
    for field, title, rules, below, unit in checks:
        value = getattr(data, field)
        if value is None:
            points = config.MISSING_WEATHER_POINTS[field]
            factors.append((title, points, "not available, scored cautiously"))
            continue
        points, label = _match(value, rules, below)
        if points:
            factors.append((title, points, f"{label} ({value:g}{unit})"))

    # Cap the combined weather contribution so one storm is not counted without limit.
    excess = sum(points for _, points, _ in factors) - config.WEATHER_CAP
    if excess > 0:
        factors.append(("Weather cap", -excess, f"weather limited to {config.WEATHER_CAP} points"))
    return factors


def categorize(score):
    for upper, name in config.CATEGORIES:
        if score <= upper:
            return name
    return config.CATEGORIES[-1][1]


def assess(data: RiskInput) -> RiskResult:
    factors = []

    # Missing or unrecognised inputs fall back to the more cautious choice.
    month = data.month if data.month in config.SEASON_POINTS else 1
    road = data.road_status if data.road_status in config.ROAD_POINTS else "unknown"
    vehicle = data.vehicle if data.vehicle in config.VEHICLE_BASE_POINTS else "motorcycle"
    access = data.seasonal_access if data.seasonal_access in config.ACCESS_POINTS else config.UNKNOWN_ACCESS
    elevation = data.elevation_m if data.elevation_m is not None else config.UNKNOWN_ELEVATION_M
    highest = max(elevation, data.pass_elevation_m or 0)

    season_note = config.SEASON_BY_MONTH[month]
    if month != data.month:
        season_note += " (month missing, winter assumed)"
    factors.append(("Season", config.SEASON_POINTS[month], season_note))

    elevation_points = next((p for minimum, p in config.ELEVATION_POINTS if highest >= minimum), 0)
    elevation_note = f"highest point about {highest:,.0f} m"
    if data.elevation_m is None:
        elevation_note += " (destination elevation unknown, high value assumed)"
    factors.append(("Elevation", elevation_points, elevation_note))

    factors.append(("Seasonal access", config.ACCESS_POINTS[access],
                    f"{access.replace('_', ' ')} at this time of year"))

    road_note = f"road reported {road}" if road != "unknown" else "road status unknown, treated as uncertain"
    factors.append(("Road condition", config.ROAD_POINTS[road], road_note))

    factors.extend(_weather_factors(data))
    if data.weather_is_fallback:
        factors.append(("Weather uncertainty", config.FALLBACK_WEATHER_POINTS,
                        "live forecast unavailable, sample values used"))

    snowing = data.snowfall_cm is not None and data.snowfall_cm > 0
    adverse = snowing or road != "open" or highest >= config.HIGH_ELEVATION_M
    vehicle_points = config.VEHICLE_BASE_POINTS[vehicle]
    if adverse:
        vehicle_points += config.VEHICLE_ADVERSE_POINTS[vehicle]
    vehicle_note = vehicle + (" in difficult conditions" if adverse else "")
    if vehicle != data.vehicle:
        vehicle_note += " (vehicle missing, motorcycle assumed)"
    factors.append(("Vehicle", vehicle_points, vehicle_note))
    if data.requires_4x4 and vehicle != "4x4":
        factors.append(("4x4 requirement", config.NEEDS_4X4_POINTS, "this route needs a 4x4"))

    total = sum(points for _, points, _ in factors)
    score = min(100, total)
    if total > 100:
        factors.append(("Score cap", 100 - total, "scores are limited to 100"))

    # Minimum scores for conditions that must never look mild.
    floors = []
    if road == "unknown":
        floors.append(("road_unknown", "unverified road"))
    if road == "restricted":
        floors.append(("road_restricted", "restricted road"))
    if access == "typically_closed":
        floors.append(("typically_closed", "route usually closed this month"))
    if vehicle == "motorcycle" and snowing:
        floors.append(("motorcycle_in_snow", "motorcycle in snow"))
    for key, reason in floors:
        if score < config.FLOORS[key]:
            factors.append(("Safety floor", config.FLOORS[key] - score, reason))
            score = config.FLOORS[key]

    if road == "closed":
        factors.append(("Confirmed closure", 100 - score, "a closed road overrides all other factors"))
        score = 100

    category = categorize(score)
    suitability, allowed = _suitability(category, road, access, vehicle, snowing)
    return RiskResult(score, category, suitability, allowed, factors,
                      _recommendations(category, road, access, vehicle, data, highest, snowing))


def _suitability(category, road, access, vehicle, snowing):
    if road == "closed":
        return "PROHIBITED: the road is closed. Do not travel.", False
    if vehicle == "motorcycle" and snowing:
        return "Not advised: do not ride a motorcycle in snow.", False
    if access == "typically_closed":
        return "Not advised: this route is usually closed in this month.", False
    if category == "Very High":
        return "Not advised: postpone the trip.", False
    if category == "High":
        return "Postpone unless local authorities confirm the route is passable.", True
    if category == "Moderate":
        return "Possible with caution after checking conditions.", True
    return "Suitable with normal mountain precautions.", True


def _recommendations(category, road, access, vehicle, data, highest, snowing):
    tips = []
    if road == "closed":
        tips.append("Wait for an official reopening. Do not look for unofficial bypasses.")
    if road == "unknown":
        tips.append("Confirm road status with the district administration or local police before leaving.")
    if road == "restricted":
        tips.append("Check which vehicles and hours are permitted under the restriction.")
    if access == "typically_closed":
        tips.append("Choose a different month or destination.")
    if snowing:
        tips.append("Carry snow chains, warm clothing, food and water.")
    if data.visibility_km is not None and data.visibility_km < 1:
        tips.append("Do not drive until visibility improves.")
    if highest >= config.HIGH_ELEVATION_M:
        tips.append("Watch for altitude sickness and ascend gradually.")
    if vehicle != "4x4" and (data.requires_4x4 or snowing):
        tips.append("Switch to a 4x4 with an experienced local driver.")
    if category in ("High", "Very High"):
        tips.append("Keep plans flexible and arrange refundable accommodation.")
    tips.append("Travel in daylight and share your route with someone.")
    return tips
