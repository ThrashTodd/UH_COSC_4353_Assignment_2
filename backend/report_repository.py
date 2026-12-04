from datetime import datetime, time, timezone
from psycopg.rows import dict_row
from db_connection import get_connection

PARTICIPATIONS_SQL = """
    SELECT
        e.entry_id::text AS entry_id,
        e.ticket_number AS ticket,
        u.username,
        COALESCE(
            NULLIF(BTRIM(CONCAT_WS(' ', p.first_name, p.last_name)), ''),
            u.username
        ) AS patient_name,
        s.service_id,
        s.service_name,
        s.expected_duration,
        e.priority_level AS priority,
        e.status,
        e.joined_at,
        serving.started_at AS service_started_at,
        e.ended_at,
        e.initial_estimated_wait_min,
        CASE
          WHEN serving.started_at >= e.joined_at
          THEN ROUND(
              EXTRACT(EPOCH FROM (serving.started_at - e.joined_at))::numeric / 60,
              1
          )
          ELSE NULL
        END AS actual_wait_min
    FROM queue_entry e
    JOIN user_credentials u ON u.user_id = e.user_id
    LEFT JOIN user_profile p ON p.user_id = u.user_id
    JOIN queue q ON q.queue_id = e.queue_id
    JOIN service s ON s.service_id = q.service_id
    LEFT JOIN LATERAL (
        SELECT MIN(h.event_time) AS started_at
        FROM queue_history h
        WHERE h.entry_id = e.entry_id AND h.event_type = 'serving'
    ) serving ON TRUE
"""

SERVICES_SQL = """
    SELECT s.service_id, s.service_name, s.expected_duration,
           s.priority_level AS priority, q.status AS queue_status
    FROM service s
    JOIN queue q ON q.service_id = s.service_id
"""


def list_participations(*, service_id=None, date_from=None, date_to=None):
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc) if date_from else None
    end = datetime.combine(date_to, time.max, tzinfo=timezone.utc) if date_to else None
    # Build only whitelisted SQL conditions; never concatenate user input.
    conditions, params = [], []
    if service_id:
        conditions.append("s.service_id = %s")
        params.append(service_id)
    if start:
        conditions.append("e.joined_at >= %s")
        params.append(start)
    if end:
        conditions.append("e.joined_at <= %s")
        params.append(end)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    sql = PARTICIPATIONS_SQL + where + " ORDER BY e.joined_at DESC, e.entry_id DESC"
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    result = []
    for row in rows:
        item = dict(row)
        if item["actual_wait_min"] is not None:
            item["actual_wait_min"] = float(item["actual_wait_min"])
        result.append(item)
    return result


def list_services(*, service_id=None):
    sql = SERVICES_SQL
    params = []
    if service_id:
        sql += " WHERE s.service_id = %s"
        params.append(service_id)
    sql += " ORDER BY s.service_name"
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]
