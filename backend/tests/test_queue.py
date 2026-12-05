import pytest
from fastapi.testclient import TestClient
from main import app
import queue_logic

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from db_connection import get_connection
import queue_repository as queue_repo
import wait_time

client = TestClient(app)

def test_list_queues(monkeypatch):
    mock_queue = [
        {
            "service_id": "genExam",
            "service_name": "General Exam",
            "isOpen": True,
            "duration": 20,
            "waiting_count": 0,
            "entries": []
        }
    ]

    monkeypatch.setattr(queue_logic, "list_queues", lambda: mock_queue)

    response = client.get("/queues")

    assert response.status_code == 200
    assert response.json() == mock_queue

def test_get_service_queue(monkeypatch):
    mock_queue = {
        "service_id": "genExam",
        "service_name": "General Exam",
        "isOpen": True,
        "duration": 20,
        "waiting_count": 0,
        "entries": []
    }

    monkeypatch.setattr(queue_logic, "get_queue", lambda service_id: mock_queue)

    response = client.get("/queues/genExam")

    assert response.status_code == 200
    assert response.json() == mock_queue

def test_get_user_queue(monkeypatch):
    mock_entry = {
        "id": "test_id",
        "username": "testUser",
        "service_id": "genExam",
        "ticket": "Q-12345678",
        "priority": "medium",
        "status": "waiting",
        "position": 1,
        "estimated_wait": 0
    }

    monkeypatch.setattr(queue_logic, "get_user_entry", lambda username: mock_entry)

    response = client.get("/queues/user/testUser")

    assert response.status_code == 200
    assert response.json() == mock_entry

def test_get_queue_entry(monkeypatch):
    mock_entry = {
        "id": "test_id",
        "username": "testUser",
        "position": 1,
        "estimated_wait": 0,
    }

    monkeypatch.setattr(queue_logic, "get_entry", lambda entry_id: mock_entry)

    response = client.get("/queues/entries/test_id")

    assert response.status_code == 200
    assert response.json() == mock_entry

def test_join_queue(monkeypatch):
    payload = {
        "service_id": "genExam",
        "username": "testUser",
        "priority": "medium"
    }

    mock_entry = {
        "id": "entry-123",
        "service_id": "genExam",
        "username": "testUser",
        "priority": "medium",
        "status": "waiting"
    }

    monkeypatch.setattr(queue_logic, "join_queue", lambda service_id, username, priority: mock_entry)

    response = client.post("/queues/join", json=payload)

    assert response.status_code == 201
    assert response.json() == mock_entry

def test_join_queue_invalid_priority():
    payload = {
        "service_id": "genExam",
        "username": "testUser",
        "priority": "urgent"
    }

    response = client.post("/queues/join", json=payload)

    assert response.status_code == 422


def test_serve_next(monkeypatch):
    mock_record = {
        "id": "entry-123",
        "username": "user1",
        "service_id": "genExam",
        "status": "served"
    }

    monkeypatch.setattr(queue_logic, "serve_next", lambda service_id: mock_record)

    response = client.post("/queues/genExam/serve-next")

    assert response.status_code == 200
    assert response.json() == mock_record


def test_leave_queue(monkeypatch):
    payload = {"username": "user1"}

    mock_record = {
        "id": "test_id",
        "username": "testUser",
        "status": "left",
    }

    monkeypatch.setattr(queue_logic, "leave_queue", lambda entry_id, username: mock_record)

    response = client.post("/queues/entries/test_id/leave", json=payload)

    assert response.status_code == 200
    assert response.json() == mock_record


def test_remove_queue_entry(monkeypatch):
    mock_record = {
        "id": "test_id",
        "username": "testUser",
        "status": "removed",
    }

    monkeypatch.setattr(queue_logic, "remove_entry", lambda entry_id: mock_record)

    response = client.delete("/queues/entries/test_id")

    assert response.status_code == 200
    assert response.json() == mock_record


def test_move_queue_entry(monkeypatch):
    mock_queue = {
        "service_id": "genExam",
        "entries": [
            {"id": "test_id", "position": 1},
            {"id": "test_id_2", "position": 2}
        ]
    }

    monkeypatch.setattr(queue_logic, "move_entry", lambda entry_id, direction: mock_queue)

    response = client.patch(
        "/queues/entries/test_id/move",
        json={"direction": "down"}
    )

    assert response.status_code == 200
    assert response.json() == mock_queue


def test_move_queue_entry_invalid_direction():
    response = client.patch("/queues/entries/test_id/move", json={"direction": "sideways"})

    assert response.status_code == 422

def test_extra_priority_high_moves_before_medium():
    rows = [
        {"entry_id": "A", "priority_level": "medium"},
        {"entry_id": "B", "priority_level": "medium"},
        {"entry_id": "C", "priority_level": "low"},
    ]
    assert queue_repo.reorder_for_priority_change(rows, "C", "high") == ["C", "A", "B"]


def test_extra_priority_high_joins_after_existing_high():
    rows = [
        {"entry_id": "A", "priority_level": "high"},
        {"entry_id": "B", "priority_level": "medium"},
        {"entry_id": "C", "priority_level": "medium"},
    ]
    assert queue_repo.reorder_for_priority_change(rows, "C", "high") == ["A", "C", "B"]


def test_extra_priority_same_level_preserves_order():
    rows = [
        {"entry_id": "A", "priority_level": "high"},
        {"entry_id": "B", "priority_level": "medium"},
    ]
    assert queue_repo.reorder_for_priority_change(rows, "B", "medium") == ["A", "B"]


def test_extra_priority_reorder_rejects_unknown_patient():
    with pytest.raises(ValueError, match="not waiting"):
        queue_repo.reorder_for_priority_change(
            [{"entry_id": "A", "priority_level": "medium"}], "missing", "high"
        )


def test_extra_priority_reorder_rejects_invalid_level():
    with pytest.raises(ValueError, match="Invalid priority"):
        queue_repo.reorder_for_priority_change(
            [{"entry_id": "A", "priority_level": "medium"}], "A", "urgent"
        )


@pytest.mark.parametrize(
    "position,duration,expected",
    [(1, 20, 0), (2, 20, 20), (4, 15, 45)],
)
def test_extra_original_wait_formula(position, duration, expected):
    assert wait_time.estimate_wait_minutes(position, duration) == expected


@pytest.mark.parametrize(
    "position,duration",
    [(0, 20), (1, 0), (True, 20), (1, True), (1.5, 20)],
)
def test_extra_wait_formula_rejects_invalid_types(position, duration):
    with pytest.raises(ValueError):
        wait_time.estimate_wait_minutes(position, duration)


def test_extra_smart_eta_without_active_treatment():
    entries = [
        {"id": "A", "priority": "high"},
        {"id": "B", "priority": "medium"},
        {"id": "C", "priority": "low"},
    ]
    result = wait_time.calculate_predictions(entries, avg_minutes=20)
    assert [e["estimated_wait"] for e in result["entries"]] == [0, 20, 40]
    # A new Medium patient joins ahead of the Low-priority patient.
    assert result["next_position"] == 3
    assert result["next_estimated_wait"] == 40


def test_extra_smart_eta_subtracts_elapsed_treatment():
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    active = {"started_at": now - timedelta(minutes=14)}
    entries = [{"id": "A", "priority": "high"}, {"id": "B", "priority": "medium"}]
    result = wait_time.calculate_predictions(entries, 24, active=active, now=now)
    assert result["remaining_current_min"] == 10
    assert [e["estimated_wait"] for e in result["entries"]] == [10, 34]
    assert result["next_estimated_wait"] == 58


def test_extra_smart_eta_active_treatment_without_start_uses_average():
    result = wait_time.calculate_predictions(
        [{"id": "A", "priority": "medium"}],
        avg_minutes=25,
        active={"started_at": None},
    )
    assert result["remaining_current_min"] == 25


def test_extra_smart_eta_overdue_treatment_has_minimum_one_minute():
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    result = wait_time.calculate_predictions(
        [{"id": "A", "priority": "medium"}], 20,
        active={"started_at": now - timedelta(minutes=40)}, now=now,
    )
    assert result["remaining_current_min"] == 1
    assert result["entries"][0]["estimated_wait"] == 1


def test_extra_smart_eta_rejects_zero_average_duration():
    with pytest.raises(ValueError, match="positive"):
        wait_time.calculate_predictions([], avg_minutes=0)


def _extra_stub_smart_eta_sources(monkeypatch, samples, entries=None, active=None):
    monkeypatch.setattr(
        wait_time.service_repo,
        "get_service",
        lambda service_id: {
            "name": "General Examination", "isOpen": True, "duration": 30,
        },
    )
    monkeypatch.setattr(
        wait_time.queue_repo, "list_waiting", lambda service_id: entries or []
    )
    monkeypatch.setattr(
        wait_time.queue_repo,
        "get_recent_treatment_minutes",
        lambda service_id, limit: samples,
    )
    monkeypatch.setattr(
        wait_time.queue_repo, "get_active_treatment", lambda service_id: active
    )


def test_extra_smart_eta_fallback_with_two_historical_samples(monkeypatch):
    _extra_stub_smart_eta_sources(monkeypatch, [20, 26])
    result = wait_time.estimate_service("gen-exam")
    assert result["estimated_duration"] == 30
    assert result["history_sample_count"] == 2
    assert result["method"] == "configured_priority_aware"


def test_extra_smart_eta_uses_three_historical_samples(monkeypatch):
    _extra_stub_smart_eta_sources(monkeypatch, [18, 24, 30])
    result = wait_time.estimate_service("gen-exam")
    assert result["estimated_duration"] == 24
    assert result["history_sample_count"] == 3
    assert result["method"] == "history_priority_aware"


def test_extra_smart_eta_missing_service_is_404(monkeypatch):
    monkeypatch.setattr(wait_time.service_repo, "get_service", lambda service_id: None)
    with pytest.raises(HTTPException) as exc:
        wait_time.estimate_service("no-such-service")
    assert exc.value.status_code == 404


def test_extra_smart_eta_current_in_service_has_zero_wait(monkeypatch):
    monkeypatch.setattr(
        wait_time,
        "estimate_service",
        lambda service_id: {
            "estimated_duration": 24,
            "method": "history_priority_aware",
            "entries": [],
        },
    )
    result = wait_time.estimate_entry({
        "id": "A", "service_id": "gen-exam", "status": "in-service",
        "estimated_wait": 99,
    })
    assert result["estimated_wait"] == 0
    assert result["estimated_duration"] == 24

def _extra_join_test_patient(client, username, service_id="gen-exam"):
    response = client.post(
        "/queues/join",
        json={"service_id": service_id, "username": username},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_extra_api_joins_at_medium_and_rejects_self_assigned_high(
    client, test_users, test_services
):
    invalid = client.post(
        "/queues/join",
        json={"service_id": "gen-exam", "username": "ArthurM", "priority": "high"},
    )
    assert invalid.status_code == 403
    joined = _extra_join_test_patient(client, "ArthurM")
    assert joined["priority"] == "medium"
    assert joined["position"] == 1


def test_extra_api_priority_update_persists_and_reorders(
    client, test_users, test_services
):
    first = _extra_join_test_patient(client, "ArthurM")
    _extra_join_test_patient(client, "SophieS")
    third = _extra_join_test_patient(client, "user1")

    changed = client.patch(
        f"/queues/entries/{third['id']}/priority", json={"priority": "high"}
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["estimated_wait"] == 0

    queue = client.get("/queues/gen-exam").json()
    assert [e["username"] for e in queue["entries"]] == [
        "user1", "ArthurM", "SophieS",
    ]
    assert [e["position"] for e in queue["entries"]] == [1, 2, 3]
    assert [e["estimated_wait"] for e in queue["entries"]] == [0, 20, 40]

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT priority_level, position FROM queue_entry WHERE entry_id = %s",
                (UUID(third["id"]),),
            )
            assert cur.fetchone() == ("high", 1)
            cur.execute(
                "SELECT priority_level FROM queue_entry WHERE entry_id = %s",
                (UUID(first["id"]),),
            )
            assert cur.fetchone()[0] == "medium"


def test_extra_api_promotions_preserve_fifo_within_high_priority(
    client, test_users, test_services
):
    _extra_join_test_patient(client, "ArthurM")
    second = _extra_join_test_patient(client, "SophieS")
    third = _extra_join_test_patient(client, "user1")

    for entry in (second, third):
        response = client.patch(
            f"/queues/entries/{entry['id']}/priority", json={"priority": "high"}
        )
        assert response.status_code == 200, response.text

    queue = client.get("/queues/gen-exam").json()
    assert [e["username"] for e in queue["entries"]] == [
        "SophieS", "user1", "ArthurM",
    ]


def test_extra_api_cannot_change_in_service_patient_priority(
    client, test_users, test_services
):
    entry = _extra_join_test_patient(client, "ArthurM")
    serving = client.post("/queues/gen-exam/call-next")
    assert serving.status_code == 200, serving.text
    assert serving.json()["id"] == entry["id"]
    changed = client.patch(
        f"/queues/entries/{entry['id']}/priority", json={"priority": "high"}
    )
    assert changed.status_code == 409


def test_extra_api_manual_move_cannot_cross_priority_groups(
    client, test_users, test_services
):
    first = _extra_join_test_patient(client, "ArthurM")
    second = _extra_join_test_patient(client, "SophieS")
    promoted = client.patch(
        f"/queues/entries/{second['id']}/priority", json={"priority": "high"}
    )
    assert promoted.status_code == 200, promoted.text
    moved = client.patch(
        f"/queues/entries/{first['id']}/move", json={"direction": "up"}
    )
    assert moved.status_code == 409


def test_extra_api_wait_preview_matches_priority_queue(
    client, test_users, test_services
):
    _extra_join_test_patient(client, "ArthurM")
    _extra_join_test_patient(client, "SophieS")
    forecast_response = client.get("/wait-times/gen-exam")
    assert forecast_response.status_code == 200, forecast_response.text
    forecast = forecast_response.json()
    assert forecast["method"] == "configured_priority_aware"
    assert forecast["history_sample_count"] == 0
    assert forecast["next_estimated_wait"] == 40
    assert [e["estimated_wait"] for e in forecast["entries"]] == [0, 20]


def test_extra_api_history_durations_drive_smart_average(
    client, test_users, test_services
):
    # Create three real completed visits in the test database, then backdate their
    # timestamp records to simulate treatments lasting 12, 16 and 20 minutes.
    for username, duration in [("ArthurM", 12), ("SophieS", 16), ("user1", 20)]:
        entry = _extra_join_test_patient(client, username)
        served = client.post("/queues/gen-exam/call-next")
        assert served.status_code == 200, served.text
        completed = client.post(f"/queues/entries/{entry['id']}/complete")
        assert completed.status_code == 200, completed.text

        entry_uuid = UUID(entry["id"])
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE queue_entry
                       SET joined_at = ended_at - INTERVAL '60 minutes'
                       WHERE entry_id = %s""",
                    (entry_uuid,),
                )
                cur.execute(
                    """UPDATE queue_history h
                       SET event_time = e.ended_at - (%s * INTERVAL '1 minute')
                       FROM queue_entry e
                       WHERE e.entry_id = h.entry_id
                         AND h.entry_id = %s
                         AND h.event_type = 'serving'""",
                    (duration, entry_uuid),
                )

    forecast = client.get("/wait-times/gen-exam")
    assert forecast.status_code == 200, forecast.text
    body = forecast.json()
    assert body["history_sample_count"] == 3
    assert body["estimated_duration"] == 16
    assert body["method"] == "history_priority_aware"