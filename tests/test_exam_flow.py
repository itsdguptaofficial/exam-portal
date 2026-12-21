from datetime import timedelta
from unittest.mock import patch

from backend.services.execution_queue import ExecutionJob, execution_queue
from backend.services.rate_limiter import rate_limiter
from backend.services.sandbox_runner import SingleExecutionResult
from backend.storage.repositories import (
    find_session,
    parse_iso,
    sessions_repo,
    to_iso,
    utc_now,
)


def _fake_execute_correct(language, source_code, stdin_data, expected_output, time_limit_ms, memory_limit_mb):
    a, b = map(int, stdin_data.strip().split())
    out = f"{a + b}\n"
    status = "AC" if (expected_output is None or out.strip() == expected_output.strip()) else "WA"
    return SingleExecutionResult(status=status, stdout=out, stderr="", runtime_ms=25, exit_code=0)


def test_full_exam_lifecycle_run_submit_and_finish(client, seeded_env):
    headers = seeded_env["student_headers"]
    exam = seeded_env["exam"]
    problem = seeded_env["problem"]

    # Student sees published open exam
    listing = client.get("/api/exams", headers=headers)
    assert listing.status_code == 200
    assert any(e["id"] == exam.id and e["availability_state"] == "open" for e in listing.json()["exams"])

    # Start exam
    start = client.post(f"/api/exams/{exam.id}/start", json={"device_type": "desktop"}, headers=headers)
    assert start.status_code == 200
    assert start.json()["status"] == "in_progress"

    # Workspace never leaks hidden test cases
    ws = client.get(f"/api/exams/{exam.id}/session", headers=headers)
    assert ws.status_code == 200
    samples = ws.json()["problems"][0]["sample_test_cases"]
    assert len(samples) == 2

    # Save draft
    draft_res = client.put(
        f"/api/exams/{exam.id}/drafts/{problem.id}",
        json={"language": "python", "code": "a, b = map(int, input().split())\nprint(a + b)"},
        headers=headers,
    )
    assert draft_res.status_code == 200

    # Mock execution runner & enqueue to test deterministic scoring end-to-end
    with patch.object(execution_queue, "enqueue", return_value=True), patch.object(
        execution_queue.runner, "execute_single_test", side_effect=_fake_execute_correct
    ):
        run_res = client.post(
            "/api/submissions/run",
            json={
                "exam_id": exam.id,
                "problem_id": problem.id,
                "language": "python",
                "source_code": "a, b = map(int, input().split())\nprint(a + b)",
            },
            headers=headers,
        )
        assert run_res.status_code == 202
        run_id = run_res.json()["submission_id"]
        execution_queue.process_job(ExecutionJob(submission_id=run_id))

        run_poll = client.get(f"/api/submissions/{run_id}", headers=headers)
        assert run_poll.status_code == 200
        assert run_poll.json()["verdict"] == "AC"
        assert run_poll.json()["total_tests"] == 2  # Samples only

        rate_limiter.reset()
        sub_res = client.post(
            "/api/submissions/submit",
            json={
                "exam_id": exam.id,
                "problem_id": problem.id,
                "language": "python",
                "source_code": "a, b = map(int, input().split())\nprint(a + b)",
            },
            headers=headers,
        )
        assert sub_res.status_code == 202
        sub_id = sub_res.json()["submission_id"]
        execution_queue.process_job(ExecutionJob(submission_id=sub_id))

        sub_poll = client.get(f"/api/submissions/{sub_id}", headers=headers)
        assert sub_poll.status_code == 200
        body = sub_poll.json()
        assert body["verdict"] == "AC"
        assert body["passed_tests"] == 4
        assert body["total_tests"] == 4
        assert body["earned_points"] == 100.0
        # Hidden test case previews must remain null
        hidden_items = [t for t in body["test_results"] if not t["is_sample"]]
        assert len(hidden_items) == 2
        assert all(t["stdout_preview"] is None and t["expected_preview"] is None for t in hidden_items)

    # Finish exam
    fin = client.post(f"/api/exams/{exam.id}/finish", json={}, headers=headers)
    assert fin.status_code == 200
    assert fin.json()["status"] == "submitted"
    assert fin.json()["total_score"] == 100.0

    # Cannot restart closed exam
    restart = client.post(f"/api/exams/{exam.id}/start", json={"device_type": "desktop"}, headers=headers)
    assert restart.status_code == 403
    assert restart.json()["code"] == "SESSION_CLOSED"


def test_expired_session_rejects_submission(client, seeded_env):
    headers = seeded_env["student_headers"]
    exam = seeded_env["exam"]
    problem = seeded_env["problem"]

    start = client.post(f"/api/exams/{exam.id}/start", json={"device_type": "desktop"}, headers=headers)
    assert start.status_code == 200

    # Force ends_at into the past beyond grace window
    session = find_session(exam.id, seeded_env["student"].id)
    past = to_iso(utc_now() - timedelta(seconds=30))
    sessions_repo.transaction(lambda items: items[session.id].update({"ends_at": past}))

    res = client.post(
        "/api/submissions/run",
        json={
            "exam_id": exam.id,
            "problem_id": problem.id,
            "language": "python",
            "source_code": "print(1)",
        },
        headers=headers,
    )
    assert res.status_code == 403
    assert parse_iso(sessions_repo.get(session.id).ends_at) < utc_now()
    assert sessions_repo.get(session.id).status == "expired"
