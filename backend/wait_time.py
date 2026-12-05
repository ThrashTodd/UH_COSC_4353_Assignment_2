from datetime import datetime, timezone
from math import ceil
from statistics import mean
from fastapi import HTTPException
import queue_repository as queue_repo
import service_repository as service_repo

HISTORY_LIMIT = 20
MIN_HISTORY_SAMPLES = 3

def _service(service_id):
    service = service_repo.get_service(service_id)

    if service is None:
        raise HTTPException(
            status_code=404,
            detail="Service not found"
        )

    return service

def estimate_wait_minutes(position: int, duration: int) -> int:
    if type(position) is not int or position < 1:
        raise ValueError("Position must be a positive integer")

    if type(duration) is not int or duration <= 0:
        raise ValueError("Duration must be a positive integer")

    return (position - 1) * duration

def calculate_predictions(
    entries,
    avg_minutes,
    active=None,
    now=None
):
    if avg_minutes <= 0:
        raise ValueError("Average duration must be positive")
    now = now or datetime.now(timezone.utc)
    remaining = 0
    if active is not None:
        started_at = active.get("started_at")
        elapsed = 0.0

        if started_at is not None:
            elapsed = max(
                0.0,
                (now - started_at).total_seconds() / 60
            )
        remaining = max(
            1,
            ceil(avg_minutes - elapsed)
        )
    enriched = []
    for index, entry in enumerate(entries):
        estimated_wait = ceil(
            remaining + index * avg_minutes
        )
        enriched.append({
            **entry,
            "estimated_wait": estimated_wait
        })
    ahead_of_new_medium = sum(
        entry["priority"] in ("high", "medium")
        for entry in entries
    )
    next_position = ahead_of_new_medium + 1
    next_wait = ceil(
        remaining + ahead_of_new_medium * avg_minutes
    )
    return {
        "entries": enriched,
        "remaining_current_min": remaining,
        "next_position": next_position,
        "next_estimated_wait": next_wait
    }


def estimate_service(service_id: str) -> dict:
    service = _service(service_id)
    entries = queue_repo.list_waiting(service_id)
    samples = queue_repo.get_recent_treatment_minutes(
        service_id,
        HISTORY_LIMIT
    )
    use_history = len(samples) >= MIN_HISTORY_SAMPLES

    if use_history:
        avg_minutes = round(mean(samples), 1)
        method = "history_priority_aware"
    else:
        avg_minutes = float(service["duration"])
        method = "configured_priority_aware"

    active = queue_repo.get_active_treatment(service_id)
    forecast = calculate_predictions(
        entries,
        avg_minutes,
        active
    )
    return {
        "service_id": service_id,
        "service_name": service["name"],
        "isOpen": service["isOpen"],
        "duration": service["duration"],
        "estimated_duration": avg_minutes,
        "history_sample_count": len(samples),
        "method": method,
        "waiting_count": len(entries),
        **forecast
    }

def estimate_entries(service_id: str, entries: list[dict]) -> list[dict]:

    forecast = estimate_service(service_id)

    by_id = {
        entry["id"]: entry
        for entry in forecast["entries"]
    }
    return [
        by_id.get(entry.get("id"), entry)
        for entry in entries
    ]

def estimate_entry(entry: dict | None) -> dict | None:
    if entry is None:
        return None
    forecast = estimate_service(entry["service_id"])
    enriched = dict(entry)
    enriched["estimated_duration"] = forecast[
        "estimated_duration"
    ]
    enriched["estimate_method"] = forecast["method"]
    if entry["status"] == "in-service":
        enriched["estimated_wait"] = 0
    else:
        for waiting in forecast["entries"]:
            if waiting["id"] == entry["id"]:
                enriched["estimated_wait"] = waiting[
                    "estimated_wait"
                ]
                break
    return enriched
