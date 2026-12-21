from datetime import timedelta
from typing import List, Literal, Optional, Tuple

from fastapi import HTTPException, status

from backend.config import settings
from backend.models.exam import ExamRecord, ExamSummary
from backend.models.problem import ProblemPublic, TestCasePublic
from backend.models.session import DeviceType, ExamSessionRecord, HeartbeatResponse
from backend.services.proctoring_service import record_violation
from backend.storage.repositories import (
    exams_repo,
    find_session,
    list_test_cases_for_problem,
    new_id,
    parse_iso,
    problems_repo,
    sessions_repo,
    to_iso,
    utc_now,
    utc_now_iso,
)


def compute_availability(exam: ExamRecord) -> Literal["upcoming", "open", "closed"]:
    now = utc_now()
    start = parse_iso(exam.window_start)
    end = parse_iso(exam.window_end)
    if now < start:
        return "upcoming"
    if now >= end:
        return "closed"
    return "open"


def compute_remaining_seconds(session: ExamSessionRecord) -> int:
    remaining = (parse_iso(session.ends_at) - utc_now()).total_seconds()
    return max(0, int(remaining))


def list_student_exams(user_id: str) -> List[ExamSummary]:
    exams = [e for e in exams_repo.list_all() if e.is_published]
    exams.sort(key=lambda e: e.window_start, reverse=True)
    summaries: List[ExamSummary] = []

    for exam in exams:
        session = find_session(exam.id, user_id)
        if session is not None and session.status == "in_progress" and utc_now() >= parse_iso(session.ends_at):
            session = expire_session_if_needed(session.id)

        my_status = session.status if session is not None else "not_started"
        my_score: Optional[float] = None
        if (
            session is not None
            and session.status in ("submitted", "locked_violation", "expired")
            and exam.show_results_after_submit
        ):
            my_score = session.total_score

        summaries.append(
            ExamSummary(
                id=exam.id,
                title=exam.title,
                description=exam.description,
                window_start=exam.window_start,
                window_end=exam.window_end,
                duration_minutes=exam.duration_minutes,
                problem_count=len(exam.problems),
                total_points=sum(p.points for p in exam.problems),
                availability_state=compute_availability(exam),
                my_session_status=my_status,
                my_score=my_score,
                max_violation_score=exam.max_violation_score,
                show_results_after_submit=exam.show_results_after_submit,
            )
        )
    return summaries


def expire_session_if_needed(session_id: str) -> ExamSessionRecord:
    now = utc_now()
    now_iso = to_iso(now)

    def _expire(items: dict) -> ExamSessionRecord:
        entry = items.get(session_id)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not found.")
        if entry["status"] == "in_progress" and now >= parse_iso(entry["ends_at"]):
            entry["status"] = "expired"
            entry["submitted_at"] = now_iso
            best_scores = entry.get("best_problem_scores", {})
            entry["total_score"] = round(sum(float(v) for v in best_scores.values()), 2)
        return ExamSessionRecord.model_validate(entry)

    return sessions_repo.transaction(_expire)


def start_or_resume_session(
    exam_id: str,
    user_id: str,
    device_type: DeviceType,
    user_agent: str,
    ip_address: str,
) -> ExamSessionRecord:
    exam = exams_repo.get(exam_id)
    if exam is None or not exam.is_published:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found or not published.")

    now = utc_now()
    now_iso = to_iso(now)

    def _start(items: dict) -> Tuple[ExamSessionRecord, Optional[str]]:
        for entry in items.values():
            if entry.get("exam_id") == exam_id and entry.get("user_id") == user_id:
                status_val = entry.get("status")
                if status_val == "in_progress":
                    if now >= parse_iso(entry["ends_at"]):
                        entry["status"] = "expired"
                        entry["submitted_at"] = now_iso
                        best_scores = entry.get("best_problem_scores", {})
                        entry["total_score"] = round(sum(float(v) for v in best_scores.values()), 2)
                        return ExamSessionRecord.model_validate(entry), "SESSION_CLOSED"
                    entry["last_heartbeat_at"] = now_iso
                    return ExamSessionRecord.model_validate(entry), None
                return ExamSessionRecord.model_validate(entry), "SESSION_CLOSED"

        window_start = parse_iso(exam.window_start)
        window_end = parse_iso(exam.window_end)
        if now < window_start:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "EXAM_NOT_OPEN", "detail": "This exam has not started yet."},
            )
        if now >= window_end:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "EXAM_WINDOW_CLOSED", "detail": "The exam window has already closed."},
            )

        ends_at = min(now + timedelta(minutes=exam.duration_minutes), window_end)
        max_possible = float(sum(p.points for p in exam.problems))

        record = ExamSessionRecord(
            id=new_id("ses"),
            exam_id=exam_id,
            user_id=user_id,
            status="in_progress",
            started_at=now_iso,
            ends_at=to_iso(ends_at),
            submitted_at=None,
            last_heartbeat_at=now_iso,
            device_type=device_type,
            user_agent=user_agent[:512],
            ip_address=ip_address[:128],
            violation_score=0,
            violation_count=0,
            best_problem_scores={},
            total_score=0.0,
            max_possible_score=max_possible,
            drafts={},
        )
        items[record.id] = record.model_dump()
        return record, None

    session, error_code = sessions_repo.transaction(_start)
    if error_code == "SESSION_CLOSED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "SESSION_CLOSED",
                "status": session.status,
                "detail": f"Exam session is already {session.status}.",
            },
        )
    return session


def get_session_workspace(exam_id: str, user_id: str) -> dict:
    exam = exams_repo.get(exam_id)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    session = find_session(exam_id, user_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not started.")

    session = expire_session_if_needed(session.id)
    ordered_refs = sorted(exam.problems, key=lambda ref: ref.order_index)
    problems_payload: List[ProblemPublic] = []

    for ref in ordered_refs:
        problem = problems_repo.get(ref.problem_id)
        if problem is None:
            continue
        samples = [
            TestCasePublic(id=tc.id, input_data=tc.input_data, expected_output=tc.expected_output)
            for tc in list_test_cases_for_problem(problem.id, sample_only=True)
        ]
        earned = float(session.best_problem_scores.get(problem.id, 0.0))
        if not exam.show_results_after_submit and session.status != "in_progress":
            earned = 0.0
        problems_payload.append(
            ProblemPublic(
                id=problem.id,
                title=problem.title,
                difficulty=problem.difficulty,
                points=ref.points,
                description_md=problem.description_md,
                input_format=problem.input_format,
                output_format=problem.output_format,
                constraints_text=problem.constraints_text,
                time_limit_ms=problem.time_limit_ms,
                memory_limit_mb=problem.memory_limit_mb,
                allowed_languages=problem.allowed_languages,
                starter_code=problem.starter_code,
                sample_test_cases=samples,
                earned_points=earned,
            )
        )

    session_dump = session.model_dump()
    if not exam.show_results_after_submit and session.status != "in_progress":
        session_dump["total_score"] = None

    return {
        "session": session_dump,
        "exam": {
            "id": exam.id,
            "title": exam.title,
            "max_violation_score": exam.max_violation_score,
            "show_results_after_submit": exam.show_results_after_submit,
            "heartbeat_interval_seconds": settings.HEARTBEAT_INTERVAL_SECONDS,
        },
        "remaining_seconds": compute_remaining_seconds(session),
        "problems": [p.model_dump() for p in problems_payload],
    }


def process_heartbeat(exam_id: str, user_id: str) -> HeartbeatResponse:
    exam = exams_repo.get(exam_id)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    session = find_session(exam_id, user_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not found.")

    now = utc_now()
    now_iso = to_iso(now)
    stale_gap = False

    if session.status == "in_progress":
        gap_seconds = (now - parse_iso(session.last_heartbeat_at)).total_seconds()
        if gap_seconds > settings.HEARTBEAT_STALE_SECONDS:
            stale_gap = True

    if stale_gap:
        record_violation(
            exam_id=exam_id,
            user_id=user_id,
            event_type="heartbeat_gap",
            metadata={"gap_seconds": str(int((now - parse_iso(session.last_heartbeat_at)).total_seconds()))},
        )

    def _update_hb(items: dict) -> ExamSessionRecord:
        entry = items.get(session.id)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not found.")
        entry["last_heartbeat_at"] = now_iso
        if entry["status"] == "in_progress" and now >= parse_iso(entry["ends_at"]):
            entry["status"] = "expired"
            entry["submitted_at"] = now_iso
            best_scores = entry.get("best_problem_scores", {})
            entry["total_score"] = round(sum(float(v) for v in best_scores.values()), 2)
        return ExamSessionRecord.model_validate(entry)

    updated = sessions_repo.transaction(_update_hb)
    return HeartbeatResponse(
        status=updated.status,
        remaining_seconds=compute_remaining_seconds(updated),
        violation_score=updated.violation_score,
        max_violation_score=exam.max_violation_score,
        server_time_utc=now_iso,
    )


def finish_session(exam_id: str, user_id: str) -> dict:
    exam = exams_repo.get(exam_id)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    session = find_session(exam_id, user_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not found.")

    now_iso = utc_now_iso()

    def _finish(items: dict) -> ExamSessionRecord:
        entry = items.get(session.id)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not found.")
        if entry["status"] == "in_progress":
            entry["status"] = "submitted"
            entry["submitted_at"] = now_iso
            best_scores = entry.get("best_problem_scores", {})
            entry["total_score"] = round(sum(float(v) for v in best_scores.values()), 2)
        return ExamSessionRecord.model_validate(entry)

    updated = sessions_repo.transaction(_finish)
    return {
        "session_id": updated.id,
        "status": updated.status,
        "submitted_at": updated.submitted_at,
        "total_score": updated.total_score if exam.show_results_after_submit else None,
        "max_possible_score": updated.max_possible_score,
        "show_results_after_submit": exam.show_results_after_submit,
    }


def verify_active_session_for_submission(exam_id: str, user_id: str) -> Tuple[ExamRecord, ExamSessionRecord]:
    exam = exams_repo.get(exam_id)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    session = find_session(exam_id, user_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Exam session has not been started.")

    if session.status != "in_progress":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Exam session is closed ({session.status}).",
        )

    deadline = parse_iso(session.ends_at) + timedelta(seconds=settings.EXAM_SUBMISSION_GRACE_SECONDS)
    if utc_now() > deadline:
        expire_session_if_needed(session.id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Exam time has expired. Submissions are no longer accepted.",
        )

    return exam, session
