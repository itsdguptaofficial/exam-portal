from typing import Dict, Literal, Optional
from pydantic import BaseModel, Field


SessionStatus = Literal["in_progress", "submitted", "locked_violation", "expired"]
DeviceType = Literal["desktop", "android", "other"]


class DraftEntry(BaseModel):
    language: Literal["python", "javascript"]
    code: str
    updated_at: str


class ExamSessionRecord(BaseModel):
    id: str                                # "ses_<uuid4>"
    exam_id: str                           # FK -> exams.id
    user_id: str                           # FK -> users.id
    status: SessionStatus
    started_at: str                        # Server-authoritative ISO-8601 UTC
    ends_at: str                           # min(started_at + duration, exam.window_end)
    submitted_at: Optional[str] = None
    last_heartbeat_at: str
    device_type: DeviceType
    user_agent: str
    ip_address: str
    violation_score: int = 0
    violation_count: int = 0
    best_problem_scores: Dict[str, float] = Field(default_factory=dict)  # {problem_id: earned_points}
    total_score: float = 0.0
    max_possible_score: float = 0.0
    drafts: Dict[str, DraftEntry] = Field(default_factory=dict)          # {problem_id: DraftEntry}


class StartExamRequest(BaseModel):
    device_type: DeviceType = "desktop"


class HeartbeatRequest(BaseModel):
    client_timestamp: Optional[str] = None


class HeartbeatResponse(BaseModel):
    status: SessionStatus
    remaining_seconds: int
    violation_score: int
    max_violation_score: int
    server_time_utc: str


class DraftUpdateRequest(BaseModel):
    language: Literal["python", "javascript"]
    code: str


class UnlockSessionRequest(BaseModel):
    extra_minutes: int = Field(default=10, ge=0, le=240)
    reset_violations: bool = True
    reason: str = Field(default="", max_length=500)
