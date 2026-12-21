from typing import Dict, Literal
from pydantic import BaseModel, Field


ViolationEventType = Literal[
    "tab_switch",
    "window_blur",
    "fullscreen_exit",
    "paste_attempt",
    "copy_attempt",
    "context_menu",
    "devtools_shortcut",
    "heartbeat_gap",
]


class ViolationRecord(BaseModel):
    id: str                                # "vio_<uuid4>"
    session_id: str                        # FK -> exam_sessions.id
    exam_id: str                           # FK -> exams.id
    user_id: str                           # FK -> users.id
    event_type: ViolationEventType
    weight_applied: int
    resulting_score: int
    metadata: Dict[str, str] = Field(default_factory=dict)  # e.g. {"device": "android", "reason": "visibility_hidden"}
    created_at: str


class ViolationCreateRequest(BaseModel):
    exam_id: str
    event_type: ViolationEventType
    metadata: Dict[str, str] = Field(default_factory=dict)


class ViolationResponse(BaseModel):
    recorded: bool
    violation_score: int
    max_violation_score: int
    session_status: Literal["in_progress", "submitted", "locked_violation", "expired"]
    warning_message: str
