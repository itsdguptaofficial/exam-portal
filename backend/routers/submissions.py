from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse

from backend.config import settings
from backend.dependencies import get_current_user, require_student
from backend.models.session import DraftEntry, DraftUpdateRequest
from backend.models.submission import RunRequest, SubmissionRecord, SubmitRequest
from backend.models.user import UserRecord
from backend.services.exam_service import verify_active_session_for_submission
from backend.services.execution_queue import execution_queue
from backend.services.rate_limiter import rate_limiter
from backend.storage.repositories import (
    find_session,
    list_submissions_for_session,
    new_id,
    problems_repo,
    sessions_repo,
    submissions_repo,
    utc_now_iso,
)

router = APIRouter(tags=["submissions"])


def _validate_problem_and_code(exam, problem_id: str, language: str, source_code: str) -> None:
    if not any(ref.problem_id == problem_id for ref in exam.problems):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Problem is not part of this exam.",
        )
    problem = problems_repo.get(problem_id)
    if problem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")
    if language not in problem.allowed_languages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language '{language}' is not allowed for this problem.",
        )
    if len(source_code.encode("utf-8")) > settings.MAX_SOURCE_CODE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Source code exceeds {settings.MAX_SOURCE_CODE_BYTES} bytes.",
        )


def _check_rate_limit(user_id: str) -> Optional[JSONResponse]:
    allowed, retry_after = rate_limiter.allow(user_id)
    if not allowed:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": f"Too many submissions. Please wait {retry_after}s and try again."},
            headers={"Retry-After": str(retry_after)},
        )
    return None


@router.post("/api/submissions/run", status_code=status.HTTP_202_ACCEPTED)
def run_code(payload: RunRequest, current_user: UserRecord = Depends(require_student)):
    exam, session = verify_active_session_for_submission(payload.exam_id, current_user.id)
    _validate_problem_and_code(exam, payload.problem_id, payload.language, payload.source_code)

    limited = _check_rate_limit(current_user.id)
    if limited is not None:
        return limited

    if payload.custom_input is not None and len(payload.custom_input.encode("utf-8")) > settings.MAX_SOURCE_CODE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Custom input is too large.",
        )

    sub = SubmissionRecord(
        id=new_id("sub"),
        session_id=session.id,
        exam_id=exam.id,
        problem_id=payload.problem_id,
        user_id=current_user.id,
        mode="run",
        language=payload.language,
        source_code=payload.source_code,
        verdict="QUEUED",
        created_at=utc_now_iso(),
    )
    submissions_repo.save(sub)

    if not execution_queue.enqueue(sub.id, custom_input=payload.custom_input):
        submissions_repo.delete(sub.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Execution queue is full. Please try again in a moment.",
        )

    return {"submission_id": sub.id, "verdict": "QUEUED"}


@router.post("/api/submissions/submit", status_code=status.HTTP_202_ACCEPTED)
def submit_code(payload: SubmitRequest, current_user: UserRecord = Depends(require_student)):
    exam, session = verify_active_session_for_submission(payload.exam_id, current_user.id)
    _validate_problem_and_code(exam, payload.problem_id, payload.language, payload.source_code)

    limited = _check_rate_limit(current_user.id)
    if limited is not None:
        return limited

    now_iso = utc_now_iso()
    sub = SubmissionRecord(
        id=new_id("sub"),
        session_id=session.id,
        exam_id=exam.id,
        problem_id=payload.problem_id,
        user_id=current_user.id,
        mode="submit",
        language=payload.language,
        source_code=payload.source_code,
        verdict="QUEUED",
        created_at=now_iso,
    )
    submissions_repo.save(sub)

    # Save draft simultaneously
    def _save_draft(items: dict) -> None:
        entry = items.get(session.id)
        if entry is not None:
            drafts = entry.setdefault("drafts", {})
            drafts[payload.problem_id] = DraftEntry(
                language=payload.language,
                code=payload.source_code,
                updated_at=now_iso,
            ).model_dump()

    sessions_repo.transaction(_save_draft)

    if not execution_queue.enqueue(sub.id):
        submissions_repo.delete(sub.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Execution queue is full. Please try again in a moment.",
        )

    return {"submission_id": sub.id, "verdict": "QUEUED"}


@router.get("/api/submissions/{submission_id}")
def get_submission(submission_id: str, current_user: UserRecord = Depends(get_current_user)):
    sub = submissions_repo.get(submission_id)
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")
    if current_user.role != "admin" and sub.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    # Defensive sanitization: never expose hidden test case stdout/expected previews
    sanitized_results = []
    for item in sub.test_results:
        item_dict = item.model_dump()
        if not item.is_sample:
            item_dict["stdout_preview"] = None
            item_dict["expected_preview"] = None
            if item.status != "RE":
                item_dict["stderr_preview"] = None
        sanitized_results.append(item_dict)

    return {
        "id": sub.id,
        "problem_id": sub.problem_id,
        "mode": sub.mode,
        "language": sub.language,
        "verdict": sub.verdict,
        "passed_tests": sub.passed_tests,
        "total_tests": sub.total_tests,
        "earned_points": sub.earned_points,
        "runtime_ms": sub.runtime_ms,
        "error_message": sub.error_message,
        "test_results": sanitized_results,
        "created_at": sub.created_at,
        "completed_at": sub.completed_at,
    }


@router.get("/api/exams/{exam_id}/submissions")
def list_my_submissions(
    exam_id: str,
    problem_id: Optional[str] = Query(default=None),
    current_user: UserRecord = Depends(require_student),
):
    session = find_session(exam_id, current_user.id)
    if session is None:
        return {"submissions": []}

    subs = [
        s
        for s in list_submissions_for_session(session.id, problem_id=problem_id)
        if s.mode == "submit"
    ]
    return {
        "submissions": [
            {
                "id": s.id,
                "problem_id": s.problem_id,
                "mode": s.mode,
                "language": s.language,
                "verdict": s.verdict,
                "passed_tests": s.passed_tests,
                "total_tests": s.total_tests,
                "earned_points": s.earned_points,
                "runtime_ms": s.runtime_ms,
                "created_at": s.created_at,
            }
            for s in subs
        ]
    }


@router.put("/api/exams/{exam_id}/drafts/{problem_id}")
def save_draft(
    exam_id: str,
    problem_id: str,
    payload: DraftUpdateRequest,
    current_user: UserRecord = Depends(require_student),
):
    exam, session = verify_active_session_for_submission(exam_id, current_user.id)
    if not any(ref.problem_id == problem_id for ref in exam.problems):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Problem is not part of this exam.")
    if len(payload.code.encode("utf-8")) > settings.MAX_SOURCE_CODE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Draft exceeds {settings.MAX_SOURCE_CODE_BYTES} bytes.",
        )

    now_iso = utc_now_iso()

    def _update(items: dict) -> None:
        entry = items.get(session.id)
        if entry is not None:
            drafts = entry.setdefault("drafts", {})
            drafts[problem_id] = DraftEntry(
                language=payload.language,
                code=payload.code,
                updated_at=now_iso,
            ).model_dump()

    sessions_repo.transaction(_update)
    return {"saved": True, "updated_at": now_iso}
