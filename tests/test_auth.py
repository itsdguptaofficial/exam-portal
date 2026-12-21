def test_register_login_and_me(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "rahul01",
            "email": "rahul@college.edu",
            "full_name": "Rahul Sharma",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 201
    user_data = reg.json()["user"]
    assert user_data["username"] == "rahul01"
    assert user_data["role"] == "student"

    # Duplicate username rejected
    dup = client.post(
        "/api/auth/register",
        json={
            "username": "Rahul01",
            "email": "other@college.edu",
            "full_name": "Other",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post("/api/auth/login", json={"identifier": "rahul01", "password": "WrongPassword"})
    assert bad_login.status_code == 401

    # Login by email works
    ok_login = client.post("/api/auth/login", json={"identifier": "rahul@college.edu", "password": "Password123!"})
    assert ok_login.status_code == 200
    token = ok_login.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "rahul@college.edu"
    assert "password_hash" not in me.json()
    assert "active_session_jti" not in me.json()


def test_single_session_jti_invalidation(client):
    client.post(
        "/api/auth/register",
        json={
            "username": "alice01",
            "email": "alice@college.edu",
            "full_name": "Alice",
            "password": "Password123!",
        },
    )

    first = client.post("/api/auth/login", json={"identifier": "alice01", "password": "Password123!"})
    token1 = first.json()["access_token"]

    second = client.post("/api/auth/login", json={"identifier": "alice01", "password": "Password123!"})
    token2 = second.json()["access_token"]

    # First token is superseded immediately
    r1 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token1}"})
    assert r1.status_code == 401
    assert r1.json().get("code") == "SESSION_SUPERSEDED"

    # Second token remains valid
    r2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"})
    assert r2.status_code == 200

    # Logout invalidates active token
    out = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token2}"})
    assert out.status_code == 200

    r3 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"})
    assert r3.status_code == 401


def test_role_based_access_control(client, seeded_env):
    student_headers = seeded_env["student_headers"]
    admin_headers = seeded_env["admin_headers"]

    # Student cannot access admin routes
    assert client.get("/api/admin/problems", headers=student_headers).status_code == 403
    assert client.get("/api/admin/exams", headers=student_headers).status_code == 403

    # Admin can access admin routes
    assert client.get("/api/admin/problems", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/exams", headers=admin_headers).status_code == 200
