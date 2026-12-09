#!/usr/bin/env bash
# Первичная настройка Superset: миграции, админ, подключение к ClickHouse.
set -euo pipefail
superset db upgrade
superset fab create-admin --username "${SUPERSET_ADMIN:-admin}" --firstname Admin \
  --lastname Kadr --email admin@example.com --password "${SUPERSET_PASSWORD:-admin}" || true
superset init
superset set-database-uri --database_name "Kadr ClickHouse" \
  --uri "clickhousedb://default:@clickhouse:8123/marts" || true
exec /usr/bin/run-server.sh
