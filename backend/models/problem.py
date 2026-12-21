from typing import Dict, List, Literal
from pydantic import BaseModel, Field, field_validator


LanguageType = Literal["python", "javascript"]
DifficultyType = Literal["easy", "medium", "hard"]


class ProblemRecord(BaseModel):
    id: str                                # "prob_<uuid4>"
    slug: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=3, max_length=150)
    difficulty: DifficultyType
    description_md: str                    # Plain text or safe Markdown problem statement
    input_format: str
    output_format: str
    constraints_text: str
    time_limit_ms: int = Field(default=2000, ge=500, le=10000)
    memory_limit_mb: int = Field(default=128, ge=32, le=512)
    allowed_languages: List[LanguageType] = Field(default_factory=lambda: ["python", "javascript"])
    starter_code: Dict[str, str] = Field(default_factory=dict)  # {"python": "...", "javascript": "..."}
    created_by: str                        # FK -> users.id
    created_at: str
    updated_at: str


class TestCaseRecord(BaseModel):
    id: str                                # "tc_<uuid4>"
    problem_id: str                        # FK -> problems.id
    input_data: str                        # Passed to container stdin
    expected_output: str                   # Compared against normalized stdout
    is_sample: bool = False                # True = visible & used by Run; False = hidden grading
    weight: int = Field(default=1, ge=1, le=100)
    order_index: int = Field(default=0, ge=0)
    created_at: str


class ProblemCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=3, max_length=150)
    difficulty: DifficultyType = "easy"
    description_md: str = Field(min_length=1)
    input_format: str = ""
    output_format: str = ""
    constraints_text: str = ""
    time_limit_ms: int = Field(default=2000, ge=500, le=10000)
    memory_limit_mb: int = Field(default=128, ge=32, le=512)
    allowed_languages: List[LanguageType] = Field(default_factory=lambda: ["python", "javascript"])
    starter_code: Dict[str, str] = Field(default_factory=dict)

    @field_validator("slug")
    @classmethod
    def clean_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("Slug is required.")
        return cleaned

    @field_validator("allowed_languages")
    @classmethod
    def ensure_languages(cls, value: List[LanguageType]) -> List[LanguageType]:
        if not value:
            raise ValueError("At least one allowed language is required.")
        return list(dict.fromkeys(value))


class ProblemUpdate(ProblemCreate):
    pass


class TestCasePublic(BaseModel):
    id: str
    input_data: str
    expected_output: str


class ProblemPublic(BaseModel):
    id: str
    title: str
    difficulty: DifficultyType
    points: int
    description_md: str
    input_format: str
    output_format: str
    constraints_text: str
    time_limit_ms: int
    memory_limit_mb: int
    allowed_languages: List[LanguageType]
    starter_code: Dict[str, str]
    sample_test_cases: List[TestCasePublic]
    earned_points: float = 0.0


class TestCaseCreate(BaseModel):
    input_data: str
    expected_output: str
    is_sample: bool = False
    weight: int = Field(default=1, ge=1, le=100)
    order_index: int = Field(default=0, ge=0)


class TestCaseUpdate(TestCaseCreate):
    pass
