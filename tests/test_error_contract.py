"""Guards the documented error contract and credential-failure status codes.

The frontend generates its client from /openapi.json, so a status code that is
raised at runtime but never declared is invisible to it. These tests fail if
that regresses.
"""

# System and deliberately-unauthenticated endpoints, exempt by design.
DOCUMENTATION_EXEMPT = {"/", "/health", "/api/v1/chatbot/triage"}

REQUIRED_CODES = ("401", "403", "404", "409")


def test_openapi_declares_error_responses(client):
    spec = client.get("/openapi.json").json()
    missing = []
    for path, operations in spec["paths"].items():
        if path in DOCUMENTATION_EXEMPT:
            continue
        for method, operation in operations.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            declared = set(operation["responses"])
            for expected in REQUIRED_CODES:
                if expected not in declared:
                    missing.append("%s %s missing %s" % (method.upper(), path, expected))
    assert not missing, "Undocumented error responses:\n" + "\n".join(sorted(missing))


def test_login_documents_rate_limit(client):
    spec = client.get("/openapi.json").json()
    responses = spec["paths"]["/api/v1/auth/login"]["post"]["responses"]
    assert "429" in responses
    assert "Retry-After" in responses["429"].get("headers", {})


def _registered_token(client, email):
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Error Contract",
            "email": email,
            "password": "VeryStrongPass123",
            "privacy_consent": True,
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "VeryStrongPass123"},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


def test_account_erasure_rejects_wrong_password_with_401(client):
    token = _registered_token(client, "erasure401@example.com")
    response = client.request(
        "DELETE",
        "/api/v1/privacy/account",
        json={"confirm": True, "password": "WrongPassword999"},
        headers={"Authorization": "Bearer " + token},
    )
    assert response.status_code == 401, response.text
    assert response.headers.get("WWW-Authenticate") == "Bearer"
