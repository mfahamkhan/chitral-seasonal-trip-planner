"""Load and validate the local destination dataset."""
import json

import config

REQUIRED_FIELDS = {
    "id", "name", "location", "latitude", "longitude", "elevation_m", "distance_km",
    "duration_hours", "best_season", "access", "requires_4x4", "route_pass",
    "activities", "advisory", "sources",
}


def load_data(path=config.DATA_FILE):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    for record in data["destinations"]:
        missing = REQUIRED_FIELDS - record.keys()
        if missing:
            raise ValueError(f"{record.get('id', '?')} is missing fields: {sorted(missing)}")
    return data


def get_by_id(records, record_id):
    for record in records:
        if record["id"] == record_id:
            return record
    raise KeyError(f"Unknown id: {record_id}")
