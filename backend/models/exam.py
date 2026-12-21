from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ExamProblemRef(BaseModel):
    problem_id: str                        # FK -> problems.id
    points: int = Field(default=100, ge=1, le=1000)
    order_index: int = Field(ge=0)


class ViolationWeights(BaseModel):
    tab_switch: int = Field(default=3, ge=0, le=100)
    window_blur: int = Field(default=2, ge=0, le=100)
    fullscreen_exit: int = Field(default=2, ge=0, le=100)
    paste_attempt: int = Field(default=3, ge=0, le=100)
    copy_attempt: int = Field(default=2, ge=0, le=100)
    context_menu: int = Field(default=1, ge=0, le=100)
    devtools_shortcut: int = Field(default=3, ge=0, le=100)
    heartbeat_gap: int = Field(default=2, ge=0, le=100)


class ExamRecord(BaseModel):
    id: str                                # "exm_<uuid4>"
    title: str = Field(min_length=3, max_length=150)
    description: str = ""
    window_start: str                      # ISO-8601 UTC earliest start time
    window_end: str                        # ISO-8601 UTC latest end time
    duration_minutes: int = Field(ge=5, le=360)
    is_published: bool = False
    show_results_after_submit: bool = True
    max_violation_score: int = Field(default=10, ge=1, le=100)
    violation_weights: ViolationWeights = Field(default_factory=ViolationWeights)
    problems: List[ExamProblemRef]         # Ordered list of assigned problems
    created_by: str                        # FK -> users.id
    created_at: str
    updated_at: str


class ExamCreate(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    description: str = ""
    window_start: str
    window_end: str
    duration_minutes: int = Field(ge=5, le=360)
    is_published: bool = False
    show_results_after_submit: bool = True
    max_violation_score: int = Field(default=10, ge=1, le=100)
    violation_weights: ViolationWeights = Field(default_factory=ViolationWeights)
    problems: List[ExamProblemRef] = Field(min_length=1)


class ExamUpdate(ExamCreate):
    pass


class ExamSummary(BaseModel):
    id: str
    title: str
    description: str
    window_start: str
    window_end: str
    duration_minutes: int
    problem_count: int
    total_points: int
    availability_state: Literal["upcoming", "open", "closed"]
    my_session_status: Literal["not_started", "in_progress", "submitted", "locked_violation", "expired"]
    my_score: Optional[float] = None
    max_violation_score: int = 10
    show_results_after_submit: bool = True
