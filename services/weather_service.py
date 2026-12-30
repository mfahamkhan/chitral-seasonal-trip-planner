"""Weather lookup with explicit source labelling and sample-data fallback."""
import os
from datetime import date, datetime, timedelta, timezone

import requests

import config

FIELDS = ["temperature_2m", "snowfall", "rain", "showers", "visibility"]


def sample_weather(month, status="Sample mode selected.", is_fallback=False):
    season = config.SEASON_BY_MONTH.get(month, "winter")
    return {
        **config.SAMPLE_WEATHER[season],
        "source": f"SAMPLE DATA (simulated {season} values, not an observation)",
        "is_live": False,
        "is_fallback": is_fallback,
        "status": status,
    }


def _values(hourly, name):
    values = [v for v in hourly.get(name, []) if v is not None]
    return values or None


def parse_forecast(payload):
    """Reduce hourly values to one day. Missing series stay None, never zero."""
    hourly = payload["hourly"]
    temps = _values(hourly, "temperature_2m")
    snow = _values(hourly, "snowfall")
    rain = _values(hourly, "rain")
    showers = _values(hourly, "showers")
    visibility = _values(hourly, "visibility")
    if not any([temps, snow, rain, visibility]):
        raise ValueError("forecast contained no usable values")
    return {
        "temperature_c": min(temps) if temps else None,
        "snowfall_cm": round(sum(snow), 1) if snow else None,
        "rainfall_mm": round(sum(rain) + sum(showers or []), 1) if rain else None,
        "visibility_km": round(min(visibility) / 1000, 2) if visibility else None,
    }


def get_weather(latitude, longitude, travel_date, today=None):
    """Fetch the forecast for travel_date; fall back to clearly labelled sample data."""
    today = today or datetime.now(timezone(timedelta(hours=5))).date()  # Pakistan time; Vercel runs in UTC

    def fallback(reason):
        return sample_weather(travel_date.month, f"Live forecast unavailable: {reason}", True)

    days_ahead = (travel_date - today).days
    if not 0 <= days_ahead < config.FORECAST_DAYS:
        return fallback(f"the travel date is outside the {config.FORECAST_DAYS}-day forecast window.")

    params = {
        "latitude": latitude, "longitude": longitude, "hourly": ",".join(FIELDS),
        "start_date": travel_date.isoformat(), "end_date": travel_date.isoformat(),
        "timezone": "Asia/Karachi",
    }
    url = config.WEATHER_URL
    key = os.getenv("WEATHER_API_KEY", "").strip()
    if key:
        url, params["apikey"] = config.WEATHER_CUSTOMER_URL, key

    try:
        response = requests.get(url, params=params, timeout=config.WEATHER_TIMEOUT_S)
        response.raise_for_status()
        values = parse_forecast(response.json())
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as error:
        # Only the error type is shown: full messages can contain the API key in the URL.
        return fallback(f"request failed ({type(error).__name__}).")

    return {
        **values,
        "source": "LIVE FORECAST from Open-Meteo.com (model forecast, not a station observation)",
        "is_live": True,
        "is_fallback": False,
        "status": f"Retrieved successfully for {travel_date.isoformat()}.",
    }
