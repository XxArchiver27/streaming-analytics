UV ?= uv
RUN = $(UV) run
MODE ?= demo
CH_BIN ?= $(HOME)/.local/clickhouse/clickhouse

.PHONY: setup test lint ingest generate clickhouse load dbt notebooks demo up down

setup:            ## установить зависимости
	$(UV) sync

test:             ## юнит-тесты (без ClickHouse)
	$(RUN) pytest -q -m "not clickhouse"

lint:             ## линтеры Python и SQL
	$(RUN) ruff check src tests airflow
	$(RUN) sqlfluff lint dbt/models sql

ingest:           ## IMDb (+ Netflix Top 10, если файлы лежат в data/raw/netflix)
	$(RUN) python -m streaming_analytics.ingestion.run

generate:         ## сгенерировать события кинотеатра «Кадр»
	$(RUN) python -m streaming_analytics.generator.run --mode $(MODE)

clickhouse:       ## локальный ClickHouse без Docker (для разработки)
	bash scripts/clickhouse_local.sh

load:             ## загрузить parquet в ClickHouse (raw)
	$(RUN) python -m streaming_analytics.loader

dbt:              ## построить витрины и прогнать тесты dbt
	cd dbt && DBT_PROFILES_DIR=. $(RUN) dbt build

notebooks:        ## выполнить аналитические ноутбуки
	$(RUN) jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb

demo: ingest generate load dbt notebooks   ## весь конвейер в демо-режиме

up:               ## ClickHouse + Airflow + Superset в Docker
	docker compose up -d

down:
	docker compose down
