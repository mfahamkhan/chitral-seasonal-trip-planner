"""FastAPI entry point for local and Vercel deployment."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Make project-root imports independent of the process working directory.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:  # dotenv is optional in deployed environments
    pass

import config
from engine.buffer_calculator import calculate_buffer
from engine.risk_engine import assess, build_risk_input
from services.itinerary_service import generate_itinerary, trip_hours
from services.weather_service import get_weather, sample_weather
from utils.data_loader import get_by_id, load_data

PUBLIC_DIR = PROJECT_ROOT / "public"
ASSETS_DIR = PROJECT_ROOT / "assets"
DATA = load_data()
DESTINATIONS = DATA["destinations"]
ORIGINS = DATA["origins"]

app = FastAPI(
    title="Chitral Seasonal Route & Weather-Risk Trip Planner",
    description="Deterministic mountain travel risk assessment and dataset-grounded itinerary planning.",
    version="1.0.0",
)
app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")


class TripRequest(BaseModel):
    origin_id: str
    destination_id: str
    travel_date: date
    vehicle: Literal["car", "4x4", "motorcycle"] = "4x4"
    road_status: Literal["unknown", "open", "restricted", "closed"] = "unknown"
    weather_mode: Literal["sample", "live", "manual"] = "sample"
    temperature_c: float | None = Field(default=None, allow_inf_nan=False)
    snowfall_cm: float | None = Field(default=None, allow_inf_nan=False)
    rainfall_mm: float | None = Field(default=None, allow_inf_nan=False)
    visibility_km: float | None = Field(default=None, allow_inf_nan=False)
    days: int = Field(default=3, ge=1, le=21)
    interests: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=300)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    # Omit the rejected input: NaN or Infinity in it cannot be encoded as JSON.
    problems = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in error.errors()]
    return JSONResponse(status_code=422, content={"detail": problems})


def _trip_records(payload: TripRequest):
    try:
        origin = get_by_id(ORIGINS, payload.origin_id)
        destination = get_by_id(DESTINATIONS, payload.destination_id)
    except KeyError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return origin, destination


def _weather_for(payload: TripRequest, destination: dict):
    month = payload.travel_date.month
    if payload.weather_mode == "sample":
        return sample_weather(month)
    if payload.weather_mode == "live":
        return get_weather(destination["latitude"], destination["longitude"], payload.travel_date)
    return {
        "temperature_c": payload.temperature_c,
        "snowfall_cm": payload.snowfall_cm,
        "rainfall_mm": payload.rainfall_mm,
        "visibility_km": payload.visibility_km,
        "source": "MANUAL ENTRY (typed by the user, not verified)",
        "is_live": False,
        "is_fallback": False,
        "status": "No weather API request made.",
    }


def _assessment(payload: TripRequest):
    origin, destination = _trip_records(payload)
    weather = _weather_for(payload, destination)
    risk_input = build_risk_input(
        origin, destination, payload.travel_date.month, payload.road_status,
        payload.vehicle, weather,
    )
    result = assess(risk_input)
    buffer = calculate_buffer(result, trip_hours(origin, destination))
    return origin, destination, weather, result, buffer


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(PUBLIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "application": "Chitral Seasonal Trip Planner"}


@app.get("/api/destinations")
def destinations():
    return {
        "origins": ORIGINS,
        "destinations": DESTINATIONS,
        "dataset_note": DATA.get("_note", ""),
    }


@app.post("/api/assess")
def assess_trip(payload: TripRequest):
    origin, destination, weather, result, buffer = _assessment(payload)
    return {
        "origin": {"id": origin["id"], "name": origin["name"]},
        "destination": destination,
        "travel_date": payload.travel_date.isoformat(),
        "weather": weather,
        "risk": {
            "score": result.score,
            "category": result.category,
            "suitability": result.suitability,
            "travel_allowed": result.travel_allowed,
            "factors": [
                {"factor": name, "points": points, "explanation": explanation}
                for name, points, explanation in result.factors
            ],
            "recommendations": result.recommendations,
        },
        "buffer": buffer,
        "advisories": {
            "destination": destination["advisory"],
            "seasonal_access": destination["access"].get(
                str(payload.travel_date.month), config.UNKNOWN_ACCESS
            ),
            "best_season": destination["best_season"],
            "origin_gateway": origin.get("gateway"),
            "origin_note": origin.get("note"),
            "gateway_access": (origin.get("gateway_access") or {}).get(str(payload.travel_date.month)),
        },
        "disclaimer": config.DISCLAIMER,
    }


@app.post("/api/itinerary")
def create_itinerary(payload: TripRequest):
    origin, destination, weather, result, buffer = _assessment(payload)
    itinerary = generate_itinerary(
        origin, destination, DESTINATIONS, payload.travel_date.month,
        payload.vehicle, payload.days, result, buffer,
        payload.interests, payload.note,
    )
    return {
        "itinerary": itinerary,
        "risk": {
            "score": result.score,
            "category": result.category,
            "travel_allowed": result.travel_allowed,
            "suitability": result.suitability,
        },
        "weather_source": weather["source"],
        "disclaimer": config.DISCLAIMER,
    }
