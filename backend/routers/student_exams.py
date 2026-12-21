from fastapi import APIRouter, Depends, Request

from backend.dependencies import get_current_user, require_student
from backend.models.session import HeartbeatRequest, StartExamRequest
from backend.models.user import UserRecord
from backend.services.exam_service import (
    compute_remaining_seconds,
    finish_session,
    get_session_workspace,
    list_student_exams,
    process_heartbeat,
    start_or_resume_session,
)
from backend.storage.repositories import utc_now_iso

router = APIRouter(prefix="/api/exams", tags=["student-exams"])


@router.get("")
def list_exams(current_user: UserRecord = Depends(get_current_user)):
    summaries = list_student_exams(current_user.id)
    return {
        "server_time_utc": utc_now_iso(),
        "exams": [s.model_dump() for s in summaries],
    }


@router.post("/{exam_id}/start")
def start_exam(
    exam_id: str,
    payload: StartExamRequest,
    request: Request,
    current_user: UserRecord = Depends(require_student),
):
    user_agent = request.headers.get("user-agent", "")
    ip_address = request.client.host if request.client else "unknown"
    session = start_or_resume_session(
        exam_id=exam_id,
        user_id=current_user.id,
        device_type=payload.device_type,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    return {
        "session_id": session.id,
        "status": session.status,
        "started_at": session.started_at,
        "ends_at": session.ends_at,
        "remaining_seconds": compute_remaining_seconds(session),
    }


@router.get("/{exam_id}/session")
def get_exam_session(exam_id: str, current_user: UserRecord = Depends(require_student)):
    return get_session_workspace(exam_id, current_user.id)


@router.post("/{exam_id}/heartbeat")
def heartbeat(
    exam_id: str,
    _: HeartbeatRequest = HeartbeatRequest(),
    current_user: UserRecord = Depends(require_student),
):
    return process_heartbeat(exam_id, current_user.id).model_dump()


@router.post("/{exam_id}/finish")
def finish_exam(exam_id: str, current_user: UserRecord = Depends(require_student)):
    return finish_session(exam_id, current_user.id)
