"""Lambda entry point for the HTTP API (payload format 2.0)."""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from shortener.repository import DynamoRepository
from shortener.service import Conflict, LinkService, NotFound, ValidationError

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_service: LinkService | None = None


def _get_service() -> LinkService:
    # Created once per execution environment so warm invocations reuse connections.
    global _service
    if _service is None:
        _service = LinkService(DynamoRepository(os.environ["TABLE_NAME"]))
    return _service


def _json(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(body),
    }


def _parse_body(event: dict) -> dict:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        payload = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise ValidationError("body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValidationError("body must be a JSON object")
    return payload


def _short_url(event: dict, code: str) -> str:
    domain = (event.get("requestContext") or {}).get("domainName")
    return f"https://{domain}/{code}" if domain else f"/{code}"


def handle(event: dict, service: LinkService) -> dict:
    route = event.get("routeKey", "")
    code = (event.get("pathParameters") or {}).get("code", "")

    try:
        if route == "POST /links":
            payload = _parse_body(event)
            link = service.create(payload.get("url"), payload.get("code"), payload.get("ttl_days"))
            link["short_url"] = _short_url(event, link["code"])
            return _json(201, link)

        if route == "GET /links/{code}":
            return _json(200, service.stats(code))

        if route == "GET /{code}":
            target = service.resolve(code)
            return {"statusCode": 301, "headers": {"Location": target, "Cache-Control": "no-store"}, "body": ""}

        if route == "GET /health":
            return _json(200, {"status": "ok"})

    except ValidationError as exc:
        return _json(400, {"error": str(exc)})
    except Conflict as exc:
        return _json(409, {"error": str(exc)})
    except NotFound:
        return _json(404, {"error": "link not found"})
    except Exception:
        logger.exception("unhandled error on %s", route)
        return _json(500, {"error": "internal error"})

    return _json(404, {"error": "route not found"})


def lambda_handler(event: dict, context: Any) -> dict:
    response = handle(event, _get_service())
    logger.info(
        "request",
        extra={"route": event.get("routeKey"), "status": response["statusCode"]},
    )
    return response
