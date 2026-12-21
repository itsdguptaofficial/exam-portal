from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Generic, List, Optional, Type, TypeVar
from uuid import uuid4

from pydantic import BaseModel

from backend.config import settings
from backend.models import (
    ExamRecord,
    ExamSessionRecord,
    ProblemRecord,
    SubmissionRecord,
    TestCaseRecord,
    UserRecord,
    ViolationRecord,
)
from backend.storage.json_store import JsonFileStore

ModelT = TypeVar("ModelT", bound=BaseModel)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4()}"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat().replace("+00:00", "Z")


def parse_iso(value: str) -> datetime:
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class TypedRepository(Generic[ModelT]):
    """Typed Pydantic wrapper over JsonFileStore with dynamic path switching."""

    def __init__(self, filename: str, model_cls: Type[ModelT], data_dir: Path):
        self.filename = filename
        self.model_cls = model_cls
        self.store = JsonFileStore(Path(data_dir) / filename)

    def rebind(self, data_dir: Path) -> None:
        self.store = JsonFileStore(Path(data_dir) / self.filename)

    def list_all(self) -> List[ModelT]:
        raw = self.store.read_all()
        return [self.model_cls.model_validate(item) for item in raw.values()]

    def get(self, item_id: str) -> Optional[ModelT]:
        raw = self.store.get(item_id)
        if raw is None:
            return None
        return self.model_cls.model_validate(raw)

    def save(self, record: ModelT) -> ModelT:
        item_id = getattr(record, "id")
        validated = self.model_cls.model_validate(record.model_dump())
        self.store.upsert(item_id, validated.model_dump())
        return validated

    def delete(self, item_id: str) -> bool:
        return self.store.delete(item_id)

    def find_one(self, predicate: Callable[[ModelT], bool]) -> Optional[ModelT]:
        for item in self.list_all():
            if predicate(item):
                return item
        return None

    def find_many(self, predicate: Callable[[ModelT], bool]) -> List[ModelT]:
        return [item for item in self.list_all() if predicate(item)]

    def transaction(self, fn: Callable[[Dict[str, dict]], object]):
        return self.store.transaction(fn)


_base_dir = settings.data_dir_path

users_repo: TypedRepository[UserRecord] = TypedRepository("users.json", UserRecord, _base_dir)
problems_repo: TypedRepository[ProblemRecord] = TypedRepository("problems.json", ProblemRecord, _base_dir)
test_cases_repo: TypedRepository[TestCaseRecord] = TypedRepository("test_cases.json", TestCaseRecord, _base_dir)
exams_repo: TypedRepository[ExamRecord] = TypedRepository("exams.json", ExamRecord, _base_dir)
sessions_repo: TypedRepository[ExamSessionRecord] = TypedRepository("exam_sessions.json", ExamSessionRecord, _base_dir)
submissions_repo: TypedRepository[SubmissionRecord] = TypedRepository("submissions.json", SubmissionRecord, _base_dir)
violations_repo: TypedRepository[ViolationRecord] = TypedRepository("violations.json", ViolationRecord, _base_dir)

ALL_REPOS = (
    users_repo,
    problems_repo,
    test_cases_repo,
    exams_repo,
    sessions_repo,
    submissions_repo,
    violations_repo,
)


def configure_data_dir(data_dir: Path) -> None:
    """Rebind all repositories to a new directory (used by pytest fixtures)."""
    path = Path(data_dir)
    path.mkdir(parents=True, exist_ok=True)
    for repo in ALL_REPOS:
        repo.rebind(path)


# Convenience lookup helpers
def find_user_by_identifier(identifier: str) -> Optional[UserRecord]:
    needle = identifier.strip().lower()
    return users_repo.find_one(
        lambda u: u.username.lower() == needle or u.email.lower() == needle
    )


def find_problem_by_slug(slug: str) -> Optional[ProblemRecord]:
    needle = slug.strip().lower()
    return problems_repo.find_one(lambda p: p.slug.lower() == needle)


def list_test_cases_for_problem(problem_id: str, sample_only: bool = False) -> List[TestCaseRecord]:
    items = test_cases_repo.find_many(
        lambda tc: tc.problem_id == problem_id and (not sample_only or tc.is_sample)
    )
    return sorted(items, key=lambda tc: (tc.order_index, tc.created_at, tc.id))


def find_session(exam_id: str, user_id: str) -> Optional[ExamSessionRecord]:
    return sessions_repo.find_one(lambda s: s.exam_id == exam_id and s.user_id == user_id)


def list_submissions_for_session(session_id: str, problem_id: Optional[str] = None) -> List[SubmissionRecord]:
    items = submissions_repo.find_many(
        lambda s: s.session_id == session_id and (problem_id is None or s.problem_id == problem_id)
    )
    return sorted(items, key=lambda s: s.created_at, reverse=True)


def list_violations_for_session(session_id: str) -> List[ViolationRecord]:
    items = violations_repo.find_many(lambda v: v.session_id == session_id)
    return sorted(items, key=lambda v: v.created_at)
