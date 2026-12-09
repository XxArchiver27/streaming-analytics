#!/usr/bin/env bash
# Локальный ClickHouse без Docker (для разработки). Docker-вариант — docker-compose.yml.
set -euo pipefail
CH_BIN="${CH_BIN:-$HOME/.local/clickhouse/clickhouse}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="$ROOT/data/clickhouse"
mkdir -p "$DATA"
cd "$DATA"
exec "$CH_BIN" server -- \
  --path="$DATA/" \
  --http_port=8123 --tcp_port=9000 \
  --listen_host=127.0.0.1 \
  --logger.console=1 --logger.level=warning
