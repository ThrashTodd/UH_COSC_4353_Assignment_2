from datetime import date

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from db_connection import get_connection
import report_logic

router = APIRouter(prefix="/reports", tags=["Reports"])
security = HTTPBasic(auto_error=False)


def require_admin(credentials: HTTPBasicCredentials | None = Depends(security)):
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator credentials required",
            headers={"WWW-Authenticate": "Basic"},
        )

    name = credentials.username.strip()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT password_hash, role FROM user_credentials WHERE username = %s",
                (name,),
            )
            user = cur.fetchone()

    supplied = credentials.password.encode("utf-8")
    valid_password = (
        user is not None
        and len(supplied) <= 72
        and bcrypt.checkpw(supplied, user[0].encode("utf-8"))
    )
    if not valid_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    if user[1] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return name


def report_filters(
    service_id: str | None = Query(None, max_length=100),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
):
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must not be after date_to")
    return {"service_id": service_id or None, "date_from": date_from, "date_to": date_to}


@router.get("/summary", dependencies=[Depends(require_admin)])
def summary(filters: dict = Depends(report_filters)):
    return report_logic.generate_report(**filters)


@router.get("/export/participations.csv", dependencies=[Depends(require_admin)])
def participation_csv(filters: dict = Depends(report_filters)):
    report = report_logic.generate_report(**filters)
    csv_text = report_logic.export_participations_csv(report)
    return Response(
        csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="queuesmart-participations.csv"'},
    )


@router.get("/export/services.csv", dependencies=[Depends(require_admin)])
def service_csv(filters: dict = Depends(report_filters)):
    report = report_logic.generate_report(**filters)
    csv_text = report_logic.export_services_csv(report)
    return Response(
        csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="queuesmart-services.csv"'},
    )
