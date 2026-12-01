#!/usr/bin/env bash
# End-to-end check against a deployed API: create -> redirect -> stats.
# Usage: ./scripts/smoke_test.sh https://abc123.execute-api.eu-west-2.amazonaws.com
set -euo pipefail

API="${1:?usage: smoke_test.sh <api-url>}"
API="${API%/}"
TARGET="https://example.com/smoke-$(date +%s)"

echo "-> health"
curl -fsS "$API/health" | grep -q '"ok"'

echo "-> create"
CREATED=$(curl -fsS -X POST "$API/links" -H 'content-type: application/json' \
  -d "{\"url\": \"$TARGET\", \"ttl_days\": 1}")
CODE=$(echo "$CREATED" | python3 -c 'import json,sys; print(json.load(sys.stdin)["code"])')
echo "   code=$CODE"

echo "-> redirect"
LOCATION=$(curl -sS -o /dev/null -w '%{redirect_url}' "$API/$CODE")
[ "$LOCATION" = "$TARGET" ] || { echo "expected redirect to $TARGET, got '$LOCATION'"; exit 1; }

echo "-> stats"
CLICKS=$(curl -fsS "$API/links/$CODE" | python3 -c 'import json,sys; print(json.load(sys.stdin)["clicks"])')
[ "$CLICKS" -ge 1 ] || { echo "expected clicks >= 1, got $CLICKS"; exit 1; }

echo "-> validation"
STATUS=$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$API/links" -H 'content-type: application/json' \
  -d '{"url": "http://169.254.169.254/"}')
[ "$STATUS" = "400" ] || { echo "expected 400 for internal URL, got $STATUS"; exit 1; }

echo "Smoke test passed"
