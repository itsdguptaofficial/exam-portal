from fastapi import APIRouter, Depends, HTTPException, status

from backend.dependencies import require_admin
from backend.models.exam import ExamCreate, ExamRecord, ExamUpdate
from backend.models.session import UnlockSessionRequest
from backend.models.user import UserRecord
from backend.services.proctoring_service import unlock_session
from backend.storage.repositories import (
    exams_repo,
    list_submissions_for_session,
    list_test_cases_for_problem,
    list_violations_for_session,
    new_id,
    parse_iso,
    problems_repo,
    sessions_repo,
    submissions_repo,
    to_iso,
    users_repo,
    utc_now_iso,
)

router = APIRouter(prefix="/api/admin", tags=["admin-exams"])


def _validate_exam_payload(payload: ExamCreate) -> None:
    try:
        start = parse_iso(payload.window_start)
        end = parse_iso(payload.window_end)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid ISO-8601 window timestamps.")
    if end <= start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="window_end must be after window_start.")

    seen = set()
    for ref in payload.problems:
        if ref.problem_id in seen:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Duplicate problem_id: {ref.problem_id}")
        seen.add(ref.problem_id)
        if problems_repo.get(ref.problem_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Referenced problem '{ref.problem_id}' does not exist.",
            )
        if len(list_test_cases_for_problem(ref.problem_id, sample_only=False)) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Problem '{ref.problem_id}' must have at least 1 test case before assigning to an exam.",
            )


@router.get("/exams")
def list_exams(_: UserRecord = Depends(require_admin)):
    exams = exams_repo.list_all()
    sessions = sessions_repo.list_all()
    exams.sort(key=lambda e: e.updated_at, reverse=True)

    counts = {}
    for s in sessions:
        bucket = counts.setdefault(s.exam_id, {"active": 0, "submitted": 0})
        if s.status == "in_progress":
            bucket["active"] += 1
        elif s.status in ("submitted", "locked_violation", "expired"):
            bucket["submitted"] += 1

    output = []
    for exam in exams:
        bucket = counts.get(exam.id, {"active": 0, "submitted": 0})
        data = exam.model_dump()
        data["active_sessions_count"] = bucket["active"]
        data["submitted_sessions_count"] = bucket["submitted"]
        output.append(data)
    return {"exams": output}


@router.post("/exams", status_code=status.HTTP_201_CREATED)
def create_exam(payload: ExamCreate, admin: UserRecord = Depends(require_admin)):
    _validate_exam_payload(payload)
    now_iso = utc_now_iso()
    ordered_problems = sorted(payload.problems, key=lambda ref: ref.order_index)
    record = ExamRecord(
        id=new_id("exm"),
        title=payload.title.strip(),
        description=payload.description,
        window_start=to_iso(parse_iso(payload.window_start)),
        window_end=to_iso(parse_iso(payload.window_end)),
        duration_minutes=payload.duration_minutes,
        is_published=payload.is_published,
        show_results_after_submit=payload.show_results_after_submit,
        max_violation_score=payload.max_violation_score,
        violation_weights=payload.violation_weights,
        problems=ordered_problems,
        created_by=admin.id,
        created_at=now_iso,
        updated_at=now_iso,
    )
    exams_repo.save(record)
    return record.model_dump()


@router.get("/exams/{exam_id}")
def get_exam(exam_id: str, _: UserRecord = Depends(require_admin)):
    exam = exams_repo.get(exam_id)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")
    return exam.model_dump()


@router.put("/exams/{exam_id}")
def update_exam(exam_id: str, payload: ExamUpdate, _: UserRecord = Depends(require_admin)):
    existing = exams_repo.get(exam_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    _validate_exam_payload(payload)
    existing_sessions = sessions_repo.find_many(lambda s: s.exam_id == exam_id)
    if existing_sessions:
        old_ids = {ref.problem_id for ref in existing.problems}
        new_ids = {ref.problem_id for ref in payload.problems}
        removed = old_ids - new_ids
        if removed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EXAM_HAS_SESSIONS",
                    "detail": "Cannot remove problems from an exam that already has student sessions.",
                    "removed_problem_ids": sorted(removed),
                },
            )

    ordered_problems = sorted(payload.problems, key=lambda ref: ref.order_index)
    updated = ExamRecord(
        id=existing.id,
        title=payload.title.strip(),
        description=payload.description,
        window_start=to_iso(parse_iso(payload.window_start)),
        window_end=to_iso(parse_iso(payload.window_end)),
        duration_minutes=payload.duration_minutes,
        is_published=payload.is_published,
        show_results_after_submit=payload.show_results_after_submit,
        max_violation_score=payload.max_violation_score,
        violation_weights=payload.violation_weights,
        problems=ordered_problems,
        created_by=existing.created_by,
        created_at=existing.created_at,
        updated_at=utc_now_iso(),
    )
    exams_repo.save(updated)
    return updated.model_dump()


@router.delete("/exams/{exam_id}")
def delete_exam(exam_id: str, _: UserRecord = Depends(require_admin)):
    existing = exams_repo.get(exam_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    if sessions_repo.find_one(lambda s: s.exam_id == exam_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete exam with existing student sessions.",
        )

    exams_repo.delete(exam_id)
    return {"deleted": True, "exam_id": exam_id}


@router.get("/exams/{exam_id}/results")
def get_exam_results(exam_id: str, _: UserRecord = Depends(require_admin)):
    exam = exams_repo.get(exam_id)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    sessions = sessions_repo.find_many(lambda s: s.exam_id == exam_id)
    users_by_id = {u.id: u for u in users_repo.list_all()}
    sub_counts = {}
    for sub in submissions_repo.find_many(lambda s: s.exam_id == exam_id and s.mode == "submit"):
        sub_counts[sub.session_id] = sub_counts.get(sub.session_id, 0) + 1

    rows = []
    for s in sessions:
        user = users_by_id.get(s.user_id)
        rows.append(
            {
                "session_id": s.id,
                "user_id": s.user_id,
                "username": user.username if user else "unknown",
                "full_name": user.full_name if user else "Unknown Student",
                "status": s.status,
                "device_type": s.device_type,
                "started_at": s.started_at,
                "submitted_at": s.submitted_at,
                "total_score": s.total_score,
                "violation_score": s.violation_score,
                "violation_count": s.violation_count,
                "submission_count": sub_counts.get(s.id, 0),
            }
        )

    rows.sort(key=lambda r: (-float(r["total_score"]), r["submitted_at"] or "9999-12-31T23:59:59Z"))
    return {
        "exam_id": exam.id,
        "exam_title": exam.title,
        "max_possible_score": float(sum(p.points for p in exam.problems)),
        "max_violation_score": exam.max_violation_score,
        "sessions": rows,
    }


@router.get("/sessions/{session_id}/audit")
def get_session_audit(session_id: str, _: UserRecord = Depends(require_admin)):
    session = sessions_repo.get(session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")

    student = users_repo.get(session.user_id)
    submissions = list_submissions_for_session(session_id)
    submissions.sort(key=lambda s: s.created_at)
    violations = list_violations_for_session(session_id)

    return {
        "session": session.model_dump(),
        "student": {
            "id": student.id if student else session.user_id,
            "username": student.username if student else "unknown",
            "full_name": student.full_name if student else "Unknown Student",
            "email": student.email if student else "",
        },
        "submissions": [sub.model_dump() for sub in submissions],
        "violations": [v.model_dump() for v in violations],
    }


@router.post("/sessions/{session_id}/unlock")
def unlock_student_session(
    session_id: str,
    payload: UnlockSessionRequest,
    _: UserRecord = Depends(require_admin),
):
    updated = unlock_session(
        session_id=session_id,
        extra_minutes=payload.extra_minutes,
        reset_violations=payload.reset_violations,
        reason=payload.reason,
    )
    return updated.model_dump()
