"""Turn a risk result into extra travel time."""
import math

import config


def calculate_buffer(result, one_way_hours):
    """Return extra hours and days. A closed or not-advised trip gets no buffer:
    waiting a fixed time does not make it acceptable."""
    if not result.travel_allowed:
        return {"applicable": False, "hours": None, "days": None,
                "text": "Not applicable: postpone and reassess when conditions change."}
    rule = config.BUFFER_RULES[result.category]
    hours = max(rule["min_hours"], rule["fraction"] * one_way_hours)
    hours = math.ceil(hours * 2) / 2  # round up to the next half hour
    text = f"+{hours:g} hours per travel leg"
    if rule["days"]:
        text += f", plus {rule['days']} spare day(s)"
    return {"applicable": True, "hours": hours, "days": rule["days"], "text": text}
