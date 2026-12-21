def test_violation_weighting_autolock_and_admin_unlock(client, seeded_env):
    s_headers = seeded_env["student_headers"]
    a_headers = seeded_env["admin_headers"]
    exam = seeded_env["exam"]

    start = client.post(f"/api/exams/{exam.id}/start", json={"device_type": "desktop"}, headers=s_headers)
    assert start.status_code == 200
    session_id = start.json()["session_id"]

    # Default weights: tab_switch=3, paste_attempt=3, window_blur=2, fullscreen_exit=2
    r1 = client.post(
        "/api/proctoring/violation",
        json={"exam_id": exam.id, "event_type": "tab_switch", "metadata": {}},
        headers=s_headers,
    )
    assert r1.status_code == 200
    assert r1.json()["violation_score"] == 3
    assert r1.json()["session_status"] == "in_progress"

    r2 = client.post(
        "/api/proctoring/violation",
        json={"exam_id": exam.id, "event_type": "paste_attempt", "metadata": {}},
        headers=s_headers,
    )
    assert r2.json()["violation_score"] == 6

    r3 = client.post(
        "/api/proctoring/violation",
        json={"exam_id": exam.id, "event_type": "window_blur", "metadata": {}},
        headers=s_headers,
    )
    assert r3.json()["violation_score"] == 8

    # Hits threshold (10) -> auto-locked
    r4 = client.post(
        "/api/proctoring/violation",
        json={"exam_id": exam.id, "event_type": "fullscreen_exit", "metadata": {}},
        headers=s_headers,
    )
    assert r4.json()["violation_score"] == 10
    assert r4.json()["session_status"] == "locked_violation"

    # Audit log shows 4 violations
    audit = client.get(f"/api/admin/sessions/{session_id}/audit", headers=a_headers)
    assert audit.status_code == 200
    assert len(audit.json()["violations"]) == 4

    # Admin unlocks & resets violations
    unlock = client.post(
        f"/api/admin/sessions/{session_id}/unlock",
        json={"extra_minutes": 15, "reset_violations": True, "reason": "Verified issue"},
        headers=a_headers,
    )
    assert unlock.status_code == 200
    assert unlock.json()["status"] == "in_progress"
    assert unlock.json()["violation_score"] == 0


def test_android_ignores_blur_and_fullscreen_exit(client, seeded_env):
    s_headers = seeded_env["student_headers"]
    exam = seeded_env["exam"]

    start = client.post(f"/api/exams/{exam.id}/start", json={"device_type": "android"}, headers=s_headers)
    assert start.status_code == 200

    # Ignored on Android
    b = client.post(
        "/api/proctoring/violation",
        json={"exam_id": exam.id, "event_type": "window_blur", "metadata": {}},
        headers=s_headers,
    )
    assert b.status_code == 200
    assert b.json()["recorded"] is False
    assert b.json()["violation_score"] == 0

    f = client.post(
        "/api/proctoring/violation",
        json={"exam_id": exam.id, "event_type": "fullscreen_exit", "metadata": {}},
        headers=s_headers,
    )
    assert f.status_code == 200
    assert f.json()["recorded"] is False
    assert f.json()["violation_score"] == 0

    # tab_switch still counted on Android
    t = client.post(
        "/api/proctoring/violation",
        json={"exam_id": exam.id, "event_type": "tab_switch", "metadata": {}},
        headers=s_headers,
    )
    assert t.status_code == 200
    assert t.json()["recorded"] is True
    assert t.json()["violation_score"] == 3
