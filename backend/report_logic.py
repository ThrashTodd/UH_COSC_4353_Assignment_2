import csv
import io
from datetime import date, datetime, timezone
from statistics import mean

import report_repository as repo


def _average(values):
    valid = [float(value) for value in values if value is not None]
    return round(mean(valid), 1) if valid else None


def _counts(records):
    return {
        "total_participations": len(records),
        "unique_patients": len({row["username"] for row in records}),
        "served": sum(row["status"] == "served" for row in records),
        "waiting": sum(row["status"] in ("waiting", "almost-ready") for row in records),
        "in_service": sum(row["status"] == "in-service" for row in records),
        "left": sum(row["status"] == "left" for row in records),
        "removed": sum(row["status"] == "removed" for row in records),
        "average_actual_wait_min": _average(
            row["actual_wait_min"] for row in records if row["status"] == "served"
        ),
        "actual_wait_samples": sum(
            row["status"] == "served" and row["actual_wait_min"] is not None
            for row in records
        ),
        "average_initial_estimated_wait_min": _average(
            row["initial_estimated_wait_min"] for row in records
        ),
    }


def generate_report(*, service_id=None, date_from=None, date_to=None):
    """Return summary, service activity, and individual participation history."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValueError("date_from cannot be later than date_to")

    records = repo.list_participations(
        service_id=service_id, date_from=date_from, date_to=date_to
    )
    services = repo.list_services(service_id=service_id)
    service_activity = []
    for service in services:
        own = [row for row in records if row["service_id"] == service["service_id"]]
        service_activity.append({**service, **_counts(own)})

    return {
        "filters": {
            "service_id": service_id,
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
            "timezone": "UTC",
            "date_filter_field": "joined_at",
        },
        "summary": _counts(records),
        "services": service_activity,
        "participations": records,
    }


def _csv_safe(value):
    """Prevent spreadsheet formula execution when opening CSV files."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat(timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        # Also catch leading spaces/newlines before a formula-like first character.
        if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
            return "'" + value
    return value


def _render_csv(columns, records):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([column[0] for column in columns])
    for record in records:
        writer.writerow([_csv_safe(record.get(column[1])) for column in columns])
    return "\ufeff" + output.getvalue()  # UTF-8 BOM for Excel compatibility


PARTICIPATION_COLUMNS = [
    ("Entry ID", "entry_id"), ("Ticket", "ticket"),
    ("Username", "username"), ("Patient Name", "patient_name"),
    ("Service ID", "service_id"), ("Service", "service_name"),
    ("Expected Duration (min)", "expected_duration"),
    ("Priority", "priority"), ("Status", "status"),
    ("Joined At (UTC)", "joined_at"),
    ("Service Started At (UTC)", "service_started_at"),
    ("Ended At (UTC)", "ended_at"),
    ("Original Estimated Wait (min)", "initial_estimated_wait_min"),
    ("Actual Wait (min)", "actual_wait_min"),
]

SERVICE_COLUMNS = [
    ("Service ID", "service_id"), ("Service", "service_name"),
    ("Expected Duration (min)", "expected_duration"),
    ("Service Priority", "priority"), ("Queue Status", "queue_status"),
    ("Total Participations", "total_participations"),
    ("Unique Patients", "unique_patients"),
    ("Served", "served"), ("Waiting", "waiting"),
    ("In Service", "in_service"), ("Left", "left"), ("Removed", "removed"),
    ("Average Actual Wait (min)", "average_actual_wait_min"),
    ("Actual Wait Samples", "actual_wait_samples"),
    ("Average Original Estimated Wait (min)", "average_initial_estimated_wait_min"),
]


def export_participations_csv(report):
    return _render_csv(PARTICIPATION_COLUMNS, report["participations"])


def export_services_csv(report):
    return _render_csv(SERVICE_COLUMNS, report["services"])
