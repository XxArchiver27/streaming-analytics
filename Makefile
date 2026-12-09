UV ?= uv
RUN = $(UV) run
MODE ?= full
CH_BIN ?= $(HOME)/.local/clickhouse/clickhouse

.PHONY: setup test lint ingest generate clickhouse load dbt notebooks all demo up down

setup:            ## установить зависимости
	$(UV) sync

test:             ## юнит-тесты (без ClickHouse)
	$(RUN) pytest -q -m "not clickhouse"

lint:             ## ruff + sqlfluff
	$(RUN) ruff check src tests scripts airflow
	$(RUN) sqlfluff lint dbt/models dbt/tests sql

ingest:           ## IMDb (+ Netflix Top 10, если файлы лежат в data/raw/netflix)
	$(RUN) python -m streaming_analytics.ingestion.run

generate:         ## сгенерировать события кинотеатра «Кадр»
	$(RUN) python -m streaming_analytics.generator.run --mode $(MODE)

clickhouse:       ## локальный ClickHouse без Docker (для разработки)
	bash scripts/clickhouse_local.sh

load:             ## загрузить parquet в ClickHouse (raw)
	$(RUN) python -m streaming_analytics.loader --mode $(MODE)

dbt:              ## построить витрины и прогнать тесты dbt
	cd dbt && DBT_PROFILES_DIR=. $(RUN) dbt build

notebooks:        ## собрать ноутбуки из notebooks/src и выполнить их
	rm -f reports/findings.json
	$(RUN) python scripts/build_notebooks.py notebooks notebooks/src/*.py
	$(RUN) jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb
	$(RUN) pytest -q tests/test_findings.py

all: ingest generate load dbt notebooks   ## весь конвейер (MODE=full)

demo:             ## быстрый прогон на 20 тыс. пользователей без ноутбуков
	$(MAKE) ingest generate load dbt MODE=demo

up:               ## ClickHouse + Airflow + Superset в Docker
	docker compose up -d

down:
	docker compose down
