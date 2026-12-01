from __future__ import annotations

import copy

import pytest

from shortener.service import LinkService


class FakeRepository:
    """In-memory stand-in with the same conditional semantics as DynamoDB."""

    def __init__(self) -> None:
        self.items: dict[str, dict] = {}

    def put_if_absent(self, item: dict) -> bool:
        if item["code"] in self.items:
            return False
        self.items[item["code"]] = copy.deepcopy(item)
        return True

    def get(self, code: str) -> dict | None:
        item = self.items.get(code)
        return copy.deepcopy(item) if item else None

    def record_click(self, code: str, now: int) -> dict | None:
        item = self.items.get(code)
        if item is None or (item.get("expires_at") is not None and item["expires_at"] <= now):
            return None
        item["clicks"] = item.get("clicks", 0) + 1
        item["last_clicked_at"] = now
        return copy.deepcopy(item)


class Clock:
    def __init__(self, now: float = 1_800_000_000) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def repo() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def service(repo: FakeRepository, clock: Clock) -> LinkService:
    return LinkService(repo=repo, clock=clock)
