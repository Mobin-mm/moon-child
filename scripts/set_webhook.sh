#!/usr/bin/env bash
# Usage: BOT_TOKEN=123:abc WEBHOOK_SECRET=some-random-string ./scripts/set_webhook.sh https://moonchild-bot.<you>.workers.dev
set -euo pipefail
: "${BOT_TOKEN:?set BOT_TOKEN}" "${WEBHOOK_SECRET:?set WEBHOOK_SECRET}"
curl -s "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
  --data-urlencode "url=${1%/}/webhook" \
  --data-urlencode "secret_token=${WEBHOOK_SECRET}" \
  --data-urlencode 'allowed_updates=["message","callback_query"]'
echo
