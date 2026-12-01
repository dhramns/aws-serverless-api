"""Integration tests for the DynamoDB repository against moto's in-memory AWS."""

from __future__ import annotations

import pytest

moto = pytest.importorskip("moto")
boto3 = pytest.importorskip("boto3")

from shortener.repository import DynamoRepository  # noqa: E402


@pytest.fixture
def table(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with moto.mock_aws():
        resource = boto3.resource("dynamodb", region_name="eu-west-2")
        tbl = resource.create_table(
            TableName="links",
            KeySchema=[{"AttributeName": "code", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "code", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield tbl


def test_put_if_absent_is_conditional(table):
    repo = DynamoRepository("links", table=table)
    item = {"code": "abc", "url": "https://example.com", "clicks": 0, "created_at": 1}

    assert repo.put_if_absent(item) is True
    assert repo.put_if_absent(item) is False


def test_record_click_increments_atomically(table):
    repo = DynamoRepository("links", table=table)
    repo.put_if_absent({"code": "abc", "url": "https://example.com", "clicks": 0, "created_at": 1})

    repo.record_click("abc", now=10)
    item = repo.record_click("abc", now=11)

    assert int(item["clicks"]) == 2
    assert int(item["last_clicked_at"]) == 11


def test_record_click_missing_or_expired_returns_none(table):
    repo = DynamoRepository("links", table=table)
    repo.put_if_absent({"code": "old", "url": "https://example.com", "clicks": 0, "created_at": 1, "expires_at": 5})

    assert repo.record_click("missing", now=10) is None
    assert repo.record_click("old", now=10) is None
