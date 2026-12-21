from typing import List, Literal, Optional
from pydantic import BaseModel, Field


VerdictType = Literal["QUEUED", "RUNNING", "AC", "WA", "TLE", "MLE", "RE", "SE"]
TestVerdictType = Literal["AC", "WA", "TLE", "MLE", "RE"]


class TestResultItem(BaseModel):
    test_case_id: str
    is_sample: bool
    status: TestVerdictType
    runtime_ms: int
    stdout_preview: Optional[str] = None   # Populated ONLY if is_sample=True (truncated to 512 chars)
    expected_preview: Optional[str] = None # Populated ONLY if is_sample=True
    stderr_preview: Optional[str] = None   # Populated ONLY if is_sample=True or RE


class SubmissionRecord(BaseModel):
    id: str                                # "sub_<uuid4>"
    session_id: str                        # FK -> exam_sessions.id
    exam_id: str                           # FK -> exams.id
    problem_id: str                        # FK -> problems.id
    user_id: str                           # FK -> users.id
    mode: Literal["run", "submit"]         # run = samples only; submit = all tests & scored
    language: Literal["python", "javascript"]
    source_code: str
    verdict: VerdictType = "QUEUED"
    passed_tests: int = 0
    total_tests: int = 0
    earned_points: float = 0.0
    runtime_ms: int = 0                    # Max runtime across test cases
    error_message: Optional[str] = None
    test_results: List[TestResultItem] = Field(default_factory=list)
    created_at: str
    completed_at: Optional[str] = None


class RunRequest(BaseModel):
    exam_id: str
    problem_id: str
    language: Literal["python", "javascript"]
    source_code: str
    custom_input: Optional[str] = None


class SubmitRequest(BaseModel):
    exam_id: str
    problem_id: str
    language: Literal["python", "javascript"]
    source_code: str
