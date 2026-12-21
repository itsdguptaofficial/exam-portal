from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import settings
from backend.main import create_app
from backend.models import ExamProblemRef, ExamRecord, ProblemRecord, TestCaseRecord, UserRecord
from backend.services.auth_service import hash_password
from backend.services.rate_limiter import rate_limiter
from backend.storage.repositories import (
    configure_data_dir,
    exams_repo,
    new_id,
    problems_repo,
    test_cases_repo,
    to_iso,
    users_repo,
    utc_now,
    utc_now_iso,
)


@pytest.fixture()
def isolated_data_dir(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    configure_data_dir(data_dir)
    rate_limiter.reset()
    yield data_dir
    configure_data_dir(settings.data_dir_path)
    rate_limiter.reset()


@pytest.fixture()
def client(isolated_data_dir):
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def seeded_env(client):
    """Creates an admin, student, 1 problem (2 sample + 2 hidden tests), and 1 open published exam."""
    now = utc_now()
    now_iso = to_iso(now)

    admin = users_repo.save(
        UserRecord(
            id=new_id("usr"),
            username="admin_test",
            email="admin@test.local",
            full_name="Admin User",
            password_hash=hash_password("AdminPass123!"),
            role="admin",
            created_at=now_iso,
            updated_at=now_iso,
        )
    )
    student = users_repo.save(
        UserRecord(
            id=new_id("usr"),
            username="student_test",
            email="student@test.local",
            full_name="Test Student",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            created_at=now_iso,
            updated_at=now_iso,
        )
    )

    problem = problems_repo.save(
        ProblemRecord(
            id=new_id("prob"),
            slug="sum-two-test",
            title="Sum Two Test",
            difficulty="easy",
            description_md="Print a + b.",
            input_format="Two ints",
            output_format="One int",
            constraints_text="-1000 <= a, b <= 1000",
            time_limit_ms=2000,
            memory_limit_mb=128,
            allowed_languages=["python", "javascript"],
            starter_code={"python": "a, b = map(int, input().split())\nprint(a + b)", "javascript": ""},
            created_by=admin.id,
            created_at=now_iso,
            updated_at=now_iso,
        )
    )

    test_cases = [
        test_cases_repo.save(
            TestCaseRecord(
                id=new_id("tc"),
                problem_id=problem.id,
                input_data="2 3\n",
                expected_output="5\n",
                is_sample=True,
                weight=1,
                order_index=0,
                created_at=now_iso,
            )
        ),
        test_cases_repo.save(
            TestCaseRecord(
                id=new_id("tc"),
                problem_id=problem.id,
                input_data="10 20\n",
                expected_output="30\n",
                is_sample=True,
                weight=1,
                order_index=1,
                created_at=now_iso,
            )
        ),
        test_cases_repo.save(
            TestCaseRecord(
                id=new_id("tc"),
                problem_id=problem.id,
                input_data="-5 5\n",
                expected_output="0\n",
                is_sample=False,
                weight=2,
                order_index=2,
                created_at=now_iso,
            )
        ),
        test_cases_repo.save(
            TestCaseRecord(
                id=new_id("tc"),
                problem_id=problem.id,
                input_data="100 250\n",
                expected_output="350\n",
                is_sample=False,
                weight=4,
                order_index=3,
                created_at=now_iso,
            )
        ),
    ]

    exam = exams_repo.save(
        ExamRecord(
            id=new_id("exm"),
            title="Midterm Test Exam",
            description="Automated test exam",
            window_start=to_iso(now - timedelta(minutes=10)),
            window_end=to_iso(now + timedelta(hours=2)),
            duration_minutes=60,
            is_published=True,
            show_results_after_submit=True,
            max_violation_score=10,
            problems=[ExamProblemRef(problem_id=problem.id, points=100, order_index=0)],
            created_by=admin.id,
            created_at=now_iso,
            updated_at=now_iso,
        )
    )

    admin_login = client.post("/api/auth/login", json={"identifier": "admin_test", "password": "AdminPass123!"})
    student_login = client.post("/api/auth/login", json={"identifier": "student_test", "password": "StudentPass123!"})

    return {
        "admin": admin,
        "student": student,
        "admin_headers": {"Authorization": f"Bearer {admin_login.json()['access_token']}"},
        "student_headers": {"Authorization": f"Bearer {student_login.json()['access_token']}"},
        "problem": problem,
        "test_cases": test_cases,
        "exam": exam,
    }
