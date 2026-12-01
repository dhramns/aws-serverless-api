"""Business rules for creating, resolving and reporting on short links."""

from __future__ import annotations

import ipaddress
import re
import secrets
import string
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from shortener.repository import Repository

ALPHABET = string.ascii_letters + string.digits
CUSTOM_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
RESERVED_CODES = {"links", "health", "api", "admin"}
MAX_URL_LENGTH = 2048
MAX_TTL_DAYS = 365
BLOCKED_HOSTS = {"localhost", "localhost.localdomain"}


class ValidationError(ValueError):
    """The request is invalid (HTTP 400)."""


class Conflict(ValueError):
    """The requested short code already exists (HTTP 409)."""


class NotFound(LookupError):
    """No live link exists for the code (HTTP 404)."""


def random_code(length: int) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def validate_url(url: object) -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValidationError("url is required")
    url = url.strip()
    if len(url) > MAX_URL_LENGTH:
        raise ValidationError(f"url must be at most {MAX_URL_LENGTH} characters")

    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValidationError("url must be an absolute http(s) URL")

    host = parts.hostname.lower()
    if host in BLOCKED_HOSTS:
        raise ValidationError("url host is not allowed")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return url
    # Refuse links to internal addresses so the service can't be used to probe them.
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
        raise ValidationError("url host is not allowed")
    return url


@dataclass
class LinkService:
    repo: Repository
    code_length: int = 7
    clock: Callable[[], float] = time.time
    code_factory: Callable[[int], str] = field(default=random_code)
    max_attempts: int = 5

    def create(self, url: object, custom_code: object = None, ttl_days: object = None) -> dict:
        clean_url = validate_url(url)
        now = int(self.clock())

        item = {"url": clean_url, "clicks": 0, "created_at": now}
        if ttl_days is not None:
            if isinstance(ttl_days, bool) or not isinstance(ttl_days, int) or not 1 <= ttl_days <= MAX_TTL_DAYS:
                raise ValidationError(f"ttl_days must be a whole number between 1 and {MAX_TTL_DAYS}")
            item["expires_at"] = now + ttl_days * 86400

        if custom_code is not None:
            if not isinstance(custom_code, str) or not CUSTOM_CODE_RE.match(custom_code):
                raise ValidationError("code must be 3-32 characters: letters, numbers, '-' or '_'")
            if custom_code.lower() in RESERVED_CODES:
                raise ValidationError("code is reserved")
            item["code"] = custom_code
            if not self.repo.put_if_absent(item):
                raise Conflict("code already in use")
            return self._public(item)

        for _ in range(self.max_attempts):
            item["code"] = self.code_factory(self.code_length)
            if self.repo.put_if_absent(item):
                return self._public(item)
        raise RuntimeError("could not allocate a unique code")

    def resolve(self, code: str) -> str:
        """Return the target URL and count the click in one atomic write."""
        item = self.repo.record_click(code, int(self.clock()))
        if item is None:
            raise NotFound(code)
        return str(item["url"])

    def stats(self, code: str) -> dict:
        item = self.repo.get(code)
        if item is None or self._expired(item):
            raise NotFound(code)
        return self._public(item)

    def _expired(self, item: dict) -> bool:
        expires_at = item.get("expires_at")
        return expires_at is not None and int(expires_at) <= int(self.clock())

    @staticmethod
    def _public(item: dict) -> dict:
        out = {
            "code": item["code"],
            "url": item["url"],
            "clicks": int(item.get("clicks", 0)),
            "created_at": int(item["created_at"]),
        }
        if item.get("expires_at") is not None:
            out["expires_at"] = int(item["expires_at"])
        return out
