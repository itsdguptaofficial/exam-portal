from datetime import timedelta
from typing import Dict, Optional

from fastapi import HTTPException, status

from backend.models.exam import ExamRecord
from backend.models.session import ExamSessionRecord
from backend.models.violation import ViolationEventType, ViolationRecord, ViolationResponse
from backend.storage.repositories import (
    exams_repo,
    find_session,
    new_id,
    parse_iso,
    sessions_repo,
    to_iso,
    utc_now,
    utc_now_iso,
    violations_repo,
)

ANDROID_IGNORED_EVENTS = {"fullscreen_exit", "window_blur"}

EVENT_LABELS = {
    "tab_switch": "Tab or app switch detected",
    "window_blur": "Browser window lost focus",
    "fullscreen_exit": "Exited fullscreen mode",
    "paste_attempt": "Paste attempt blocked",
    "copy_attempt": "Copy attempt blocked",
    "context_menu": "Context menu blocked",
    "devtools_shortcut": "Developer tools shortcut blocked",
    "heartbeat_gap": "Connection/heartbeat gap detected",
}


def record_violation(
    exam_id: str,
    user_id: str,
    event_type: ViolationEventType,
    metadata: Optional[Dict[str, str]] = None,
) -> ViolationResponse:
    exam = exams_repo.get(exam_id)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")

    session_lookup = find_session(exam_id, user_id)
    if session_lookup is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not found.")

    if session_lookup.status != "in_progress":
        return ViolationResponse(
            recorded=False,
            violation_score=session_lookup.violation_score,
            max_violation_score=exam.max_violation_score,
            session_status=session_lookup.status,
            warning_message=f"Session is already {session_lookup.status}.",
        )

    # Android false-positive exemption: ignore fullscreen_exit and window_blur
    if session_lookup.device_type == "android" and event_type in ANDROID_IGNORED_EVENTS:
        return ViolationResponse(
            recorded=False,
            violation_score=session_lookup.violation_score,
            max_violation_score=exam.max_violation_score,
            session_status=session_lookup.status,
            warning_message="Event ignored on Android to avoid soft-keyboard/notification false positives.",
        )

    weight = int(getattr(exam.violation_weights, event_type, 0))
    now_iso = utc_now_iso()
    meta_dict = dict(metadata or {})

    violation_to_save: Optional[ViolationRecord] = None

    def _apply_violation(items: dict) -> ExamSessionRecord:
        nonlocal violation_to_save
        entry = items.get(session_lookup.id)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam session not found.")
        if entry["status"] != "in_progress":
            return ExamSessionRecord.model_validate(entry)

        new_score = int(entry.get("violation_score", 0)) + weight
        new_count = int(entry.get("violation_count", 0)) + 1
        entry["violation_score"] = new_score
        entry["violation_count"] = new_count

        if new_score >= exam.max_violation_score:
            entry["status"] = "locked_violation"
            entry["submitted_at"] = now_iso
            best_scores = entry.get("best_problem_scores", {})
            entry["total_score"] = round(sum(float(v) for v in best_scores.values()), 2)

        violation_to_save = ViolationRecord(
            id=new_id("vio"),
            session_id=session_lookup.id,
            exam_id=exam_id,
            user_id=user_id,
            event_type=event_type,
            weight_applied=weight,
            resulting_score=new_score,
            metadata=meta_dict,
            created_at=now_iso,
        )
        return ExamSessionRecord.model_validate(entry)

    updated = sessions_repo.transaction(_apply_violation)
    if violation_to_save is not None:
        violations_repo.save(violation_to_save)

    label = EVENT_LABELS.get(event_type, event_type)
    if updated.status == "locked_violation":
        message = (
            f"{label} ({updated.violation_score}/{exam.max_violation_score} points). "
            "Your exam has been locked due to exceeding the violation limit."
        )
    else:
        message = f"{label} ({updated.violation_score}/{exam.max_violation_score} points)."

    return ViolationResponse(
        recorded=violation_to_save is not None,
        violation_score=updated.violation_score,
        max_violation_score=exam.max_violation_score,
        session_status=updated.status,
        warning_message=message,
    )


def unlock_session(
    session_id: str,
    extra_minutes: int = 10,
    reset_violations: bool = True,
    reason: str = "",
) -> ExamSessionRecord:
    now = utc_now()

    def _unlock(items: dict) -> ExamSessionRecord:
        entry = items.get(session_id)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
        entry["status"] = "in_progress"
        entry["submitted_at"] = None
        if reset_violations:
            entry["violation_score"] = 0
        current_end = parse_iso(entry["ends_at"])
        base_time = max(now, current_end)
        entry["ends_at"] = to_iso(base_time + timedelta(minutes=extra_minutes))
        entry["last_heartbeat_at"] = to_iso(now)
        return ExamSessionRecord.model_validate(entry)

    return sessions_repo.transaction(_unlock)
