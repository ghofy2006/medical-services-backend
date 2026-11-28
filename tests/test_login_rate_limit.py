from app.rate_limit import login_limiter


def _register(client, email):
    client.post("/api/v1/auth/register", json={
        "full_name": "Rate Test",
        "email": email,
        "password": "VeryStrongPass123",
        "privacy_consent": True,
    })


def test_login_blocked_after_too_many_attempts(client):
    login_limiter._hits.clear()
    _register(client, "ratelimit@example.com")
    bad = {"email": "ratelimit@example.com", "password": "WrongPassword999"}
    for _ in range(20):
        assert client.post("/api/v1/auth/login", json=bad).status_code == 401
    blocked = client.post("/api/v1/auth/login", json=bad)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    login_limiter._hits.clear()
