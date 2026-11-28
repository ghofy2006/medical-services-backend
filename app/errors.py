"""Error responses declared on API routers.

FastAPI only publishes the response codes an endpoint declares. Raising
HTTPException at runtime does not add that code to the OpenAPI schema, so a
client generated from /openapi.json knows about 200/201 and the automatic 422
only, and has no branch for 401, 403, 404 or 409 even though the API returns
them constantly.

Attaching these maps to APIRouter(responses=...) documents the codes across
every operation on the router at once, without repeating a responses= argument
on each decorator.
"""

# Codes any authenticated resource endpoint may return.
ERROR_RESPONSES = {
    400: {"description": "Request rejected by a business rule"},
    401: {"description": "Missing or invalid credentials, including a missing or invalid MFA code"},
    403: {"description": "Authenticated but not permitted to perform this action"},
    404: {"description": "Resource not found"},
    409: {"description": "Request conflicts with the current state of the resource"},
}

# Only /auth/login is rate limited, so 429 is declared there and not router-wide.
LOGIN_RATE_LIMIT_RESPONSE = {
    429: {
        "description": "Too many login attempts; retry after the number of seconds in the Retry-After header",
        "headers": {
            "Retry-After": {
                "description": "Seconds to wait before retrying",
                "schema": {"type": "integer"},
            }
        },
    }
}
