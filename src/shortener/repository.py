"""Persistence. The service depends on the Repository protocol, not on DynamoDB."""

from __future__ import annotations

from typing import Any, Protocol


class Repository(Protocol):
    def put_if_absent(self, item: dict) -> bool: ...

    def get(self, code: str) -> dict | None: ...

    def record_click(self, code: str, now: int) -> dict | None: ...


class DynamoRepository:
    """DynamoDB implementation. Every write is a single conditional request."""

    def __init__(self, table_name: str, table: Any = None) -> None:
        if table is None:
            import boto3  # available in the Lambda runtime

            table = boto3.resource("dynamodb").Table(table_name)
        self._table = table

    @staticmethod
    def _is_condition_failure(exc: Exception) -> bool:
        response = getattr(exc, "response", {}) or {}
        return response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"

    def put_if_absent(self, item: dict) -> bool:
        try:
            self._table.put_item(Item=item, ConditionExpression="attribute_not_exists(code)")
            return True
        except Exception as exc:
            if self._is_condition_failure(exc):
                return False
            raise

    def get(self, code: str) -> dict | None:
        return self._table.get_item(Key={"code": code}).get("Item")

    def record_click(self, code: str, now: int) -> dict | None:
        try:
            response = self._table.update_item(
                Key={"code": code},
                UpdateExpression="ADD clicks :one SET last_clicked_at = :now",
                ConditionExpression=(
                    "attribute_exists(code) AND (attribute_not_exists(expires_at) OR expires_at > :now)"
                ),
                ExpressionAttributeValues={":one": 1, ":now": now},
                ReturnValues="ALL_NEW",
            )
            return response["Attributes"]
        except Exception as exc:
            if self._is_condition_failure(exc):
                return None
            raise
