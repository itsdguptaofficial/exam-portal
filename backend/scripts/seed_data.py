"""Idempotently seed default admin, sample student, 2 coding problems, and 1 published exam."""

from datetime import timedelta

from backend.config import settings
from backend.models import ExamProblemRef, ExamRecord, ProblemRecord, TestCaseRecord, UserRecord
from backend.services.auth_service import hash_password
from backend.storage.repositories import (
    exams_repo,
    find_problem_by_slug,
    find_user_by_identifier,
    list_test_cases_for_problem,
    new_id,
    problems_repo,
    test_cases_repo,
    to_iso,
    users_repo,
    utc_now,
    utc_now_iso,
)


def ensure_user(username: str, email: str, full_name: str, password: str, role: str) -> UserRecord:
    existing = find_user_by_identifier(username) or find_user_by_identifier(email)
    if existing is not None:
        return existing
    now_iso = utc_now_iso()
    user = UserRecord(
        id=new_id("usr"),
        username=username,
        email=email.lower(),
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
        active_session_jti=None,
        created_at=now_iso,
        updated_at=now_iso,
    )
    return users_repo.save(user)


def ensure_problem_with_cases(created_by: str, problem_data: dict, cases_data: list) -> ProblemRecord:
    existing = find_problem_by_slug(problem_data["slug"])
    if existing is not None:
        if not list_test_cases_for_problem(existing.id):
            _seed_cases(existing.id, cases_data)
        return existing

    now_iso = utc_now_iso()
    record = ProblemRecord(
        id=new_id("prob"),
        created_by=created_by,
        created_at=now_iso,
        updated_at=now_iso,
        **problem_data,
    )
    problems_repo.save(record)
    _seed_cases(record.id, cases_data)
    return record


def _seed_cases(problem_id: str, cases_data: list) -> None:
    now_iso = utc_now_iso()
    for idx, case in enumerate(cases_data):
        tc = TestCaseRecord(
            id=new_id("tc"),
            problem_id=problem_id,
            input_data=case["input_data"],
            expected_output=case["expected_output"],
            is_sample=case["is_sample"],
            weight=case.get("weight", 1),
            order_index=idx,
            created_at=now_iso,
        )
        test_cases_repo.save(tc)


def seed_all() -> None:
    admin = ensure_user(
        username=settings.SEED_ADMIN_USERNAME,
        email=settings.SEED_ADMIN_EMAIL,
        full_name="Portal Administrator",
        password=settings.SEED_ADMIN_PASSWORD,
        role="admin",
    )
    student = ensure_user(
        username="student",
        email="student@examportal.local",
        full_name="Sample Student",
        password="StudentPass123!",
        role="student",
    )

    sum_problem = ensure_problem_with_cases(
        created_by=admin.id,
        problem_data={
            "slug": "sum-of-two-numbers",
            "title": "Sum of Two Numbers",
            "difficulty": "easy",
            "description_md": (
                "Given two integers A and B separated by whitespace, compute and print their sum."
            ),
            "input_format": "A single line containing two space-separated integers A and B.",
            "output_format": "Print a single integer representing A + B.",
            "constraints_text": "-10^9 <= A, B <= 10^9",
            "time_limit_ms": 2000,
            "memory_limit_mb": 128,
            "allowed_languages": ["python", "javascript"],
            "starter_code": {
                "python": "def solve():\n    a, b = map(int, input().split())\n    print(a + b)\n\nsolve()\n",
                "javascript": (
                    "const fs = require('fs');\n"
                    "const [a, b] = fs.readFileSync(0, 'utf8').trim().split(/\\s+/).map(Number);\n"
                    "console.log(a + b);\n"
                ),
            },
        },
        cases_data=[
            {"input_data": "3 5\n", "expected_output": "8\n", "is_sample": True, "weight": 1},
            {"input_data": "-10 4\n", "expected_output": "-6\n", "is_sample": True, "weight": 1},
            {"input_data": "0 0\n", "expected_output": "0\n", "is_sample": False, "weight": 2},
            {"input_data": "1000000000 1000000000\n", "expected_output": "2000000000\n", "is_sample": False, "weight": 3},
            {"input_data": "-999999999 -1\n", "expected_output": "-1000000000\n", "is_sample": False, "weight": 3},
        ],
    )

    reverse_problem = ensure_problem_with_cases(
        created_by=admin.id,
        problem_data={
            "slug": "reverse-a-string",
            "title": "Reverse a String",
            "difficulty": "easy",
            "description_md": (
                "Given a single line of text, output the string with its characters in reverse order."
            ),
            "input_format": "A single line containing a non-empty string S.",
            "output_format": "Print the reversed string.",
            "constraints_text": "1 <= len(S) <= 10^5",
            "time_limit_ms": 2000,
            "memory_limit_mb": 128,
            "allowed_languages": ["python", "javascript"],
            "starter_code": {
                "python": "import sys\n\ns = sys.stdin.readline().rstrip('\\r\\n')\nprint(s[::-1])\n",
                "javascript": (
                    "const fs = require('fs');\n"
                    "const s = fs.readFileSync(0, 'utf8').replace(/\\r?\\n$/, '');\n"
                    "console.log(s.split('').reverse().join(''));\n"
                ),
            },
        },
        cases_data=[
            {"input_data": "hello\n", "expected_output": "olleh\n", "is_sample": True, "weight": 1},
            {"input_data": "CodeExam\n", "expected_output": "maxEedoC\n", "is_sample": True, "weight": 1},
            {"input_data": "a\n", "expected_output": "a\n", "is_sample": False, "weight": 2},
            {"input_data": "12345 67890\n", "expected_output": "09876 54321\n", "is_sample": False, "weight": 3},
            {"input_data": "racecar\n", "expected_output": "racecar\n", "is_sample": False, "weight": 3},
        ],
    )

    sample_title = "Sample Practice Coding Exam"
    if exams_repo.find_one(lambda e: e.title == sample_title) is None:
        now = utc_now()
        now_iso = to_iso(now)
        exam = ExamRecord(
            id=new_id("exm"),
            title=sample_title,
            description="Practice exam with 2 starter problems (Python 3 & JavaScript).",
            window_start=to_iso(now - timedelta(hours=1)),
            window_end=to_iso(now + timedelta(days=30)),
            duration_minutes=60,
            is_published=True,
            show_results_after_submit=True,
            max_violation_score=10,
            problems=[
                ExamProblemRef(problem_id=sum_problem.id, points=50, order_index=0),
                ExamProblemRef(problem_id=reverse_problem.id, points=50, order_index=1),
            ],
            created_by=admin.id,
            created_at=now_iso,
            updated_at=now_iso,
        )
        exams_repo.save(exam)

    print("Seed completed successfully.")
    print(f"  Admin user   : {admin.username} ({admin.email})")
    print(f"  Student user : {student.username} ({student.email})")
    print(f"  Problems     : {sum_problem.title}, {reverse_problem.title}")


if __name__ == "__main__":
    seed_all()
