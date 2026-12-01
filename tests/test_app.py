from __future__ import annotations

import base64
import json

from shortener.app import handle


def event(route: str, body: dict | str | None = None, code: str | None = None, b64: bool = False) -> dict:
    raw = body if isinstance(body, str) or body is None else json.dumps(body)
    if b64 and raw is not None:
        raw = base64.b64encode(raw.encode()).decode()
    return {
        "routeKey": route,
        "body": raw,
        "isBase64Encoded": b64,
        "pathParameters": {"code": code} if code else None,
        "requestContext": {"domainName": "abc123.execute-api.eu-west-2.amazonaws.com"},
    }


def body(response: dict) -> dict:
    return json.loads(response["body"])


def test_create_returns_201_with_short_url(service):
    response = handle(event("POST /links", {"url": "https://example.com"}), service)

    assert response["statusCode"] == 201
    created = body(response)
    assert created["short_url"] == f"https://abc123.execute-api.eu-west-2.amazonaws.com/{created['code']}"


def test_create_accepts_base64_bodies(service):
    response = handle(event("POST /links", {"url": "https://example.com"}, b64=True), service)

    assert response["statusCode"] == 201


def test_redirect_and_stats(service):
    code = body(handle(event("POST /links", {"url": "https://example.com", "code": "demo"}), service))["code"]

    redirect = handle(event("GET /{code}", code=code), service)
    assert redirect["statusCode"] == 301
    assert redirect["headers"]["Location"] == "https://example.com"

    stats = handle(event("GET /links/{code}", code=code), service)
    assert body(stats)["clicks"] == 1


def test_validation_error_is_400(service):
    response = handle(event("POST /links", {"url": "not a url"}), service)

    assert response["statusCode"] == 400
    assert "url" in body(response)["error"]


def test_bad_json_is_400(service):
    assert handle(event("POST /links", "{not json"), service)["statusCode"] == 400


def test_non_object_json_is_400(service):
    assert handle(event("POST /links", "[1, 2]"), service)["statusCode"] == 400


def test_conflict_is_409(service):
    handle(event("POST /links", {"url": "https://a.example", "code": "same"}), service)

    assert handle(event("POST /links", {"url": "https://b.example", "code": "same"}), service)["statusCode"] == 409


def test_unknown_code_is_404(service):
    assert handle(event("GET /{code}", code="missing"), service)["statusCode"] == 404


def test_health(service):
    assert body(handle(event("GET /health"), service)) == {"status": "ok"}


def test_unknown_route_is_404(service):
    assert handle(event("DELETE /links/{code}", code="x"), service)["statusCode"] == 404


def test_unexpected_errors_are_500_without_leaking_details(service, monkeypatch):
    def boom(*_args, **_kwargs):
        raise KeyError("secret internals")

    monkeypatch.setattr(service, "stats", boom)
    response = handle(event("GET /links/{code}", code="x"), service)

    assert response["statusCode"] == 500
    assert "secret" not in response["body"]
