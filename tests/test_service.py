from __future__ import annotations

import itertools

import pytest

from shortener.service import Conflict, LinkService, NotFound, ValidationError, validate_url


@pytest.mark.parametrize(
    "url",
    ["https://example.com", "http://example.com/a?b=c#d", "https://8.8.8.8/dns"],
)
def test_valid_urls_are_accepted(url):
    assert validate_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "   ",
        "example.com",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "http://localhost:8080",
        "http://127.0.0.1/admin",
        "http://10.0.0.5/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "https://example.com/" + "a" * 2100,
    ],
)
def test_invalid_urls_are_rejected(url):
    with pytest.raises(ValidationError):
        validate_url(url)


def test_create_generates_a_code(service, repo):
    link = service.create("https://example.com")

    assert len(link["code"]) == 7
    assert link["clicks"] == 0
    assert link["code"] in repo.items


def test_create_retries_on_collision(repo, clock):
    codes = itertools.chain(["taken", "taken", "fresh"])
    service = LinkService(repo=repo, clock=clock, code_factory=lambda _n: next(codes))
    repo.put_if_absent({"code": "taken", "url": "https://a.example", "created_at": 0})

    assert service.create("https://b.example")["code"] == "fresh"


def test_create_gives_up_after_max_attempts(repo, clock):
    service = LinkService(repo=repo, clock=clock, code_factory=lambda _n: "same", max_attempts=3)
    repo.put_if_absent({"code": "same", "url": "https://a.example", "created_at": 0})

    with pytest.raises(RuntimeError):
        service.create("https://b.example")


def test_custom_code(service):
    assert service.create("https://example.com", custom_code="my-link")["code"] == "my-link"


def test_custom_code_conflict(service):
    service.create("https://example.com", custom_code="dupe")

    with pytest.raises(Conflict):
        service.create("https://other.example", custom_code="dupe")


@pytest.mark.parametrize("code", ["ab", "has space", "x" * 33, "links", "HEALTH", 123])
def test_bad_custom_codes(service, code):
    with pytest.raises(ValidationError):
        service.create("https://example.com", custom_code=code)


@pytest.mark.parametrize("ttl", [0, 366, -1, 1.5, "7", True])
def test_bad_ttl(service, ttl):
    with pytest.raises(ValidationError):
        service.create("https://example.com", ttl_days=ttl)


def test_resolve_counts_clicks(service):
    code = service.create("https://example.com")["code"]

    assert service.resolve(code) == "https://example.com"
    service.resolve(code)

    assert service.stats(code)["clicks"] == 2


def test_resolve_unknown_code(service):
    with pytest.raises(NotFound):
        service.resolve("nope")


def test_expired_links_are_gone(service, clock):
    code = service.create("https://example.com", ttl_days=1)["code"]
    clock.now += 86400

    with pytest.raises(NotFound):
        service.resolve(code)
    with pytest.raises(NotFound):
        service.stats(code)


def test_link_is_live_until_expiry(service, clock):
    link = service.create("https://example.com", ttl_days=1)
    clock.now += 86399

    assert service.resolve(link["code"]) == "https://example.com"
    assert link["expires_at"] == int(clock.now) + 1
