"""Daily pipeline of the «Кадр» analytics warehouse.

events → ClickHouse raw → dbt staging/marts → dbt tests. In production the first task would
pull yesterday's export from the event bus; here it regenerates the simulated tables.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

PROJECT = "/opt/project"
ENV = {"CLICKHOUSE_HOST": "clickhouse", "PYTHONPATH": f"{PROJECT}/src"}

default_args = {
    "owner": "analytics",
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
}

with DAG(
    dag_id="kadr_daily",
    description="Kadr: raw load → dbt build (models + tests)",
    schedule="0 4 * * *",  # 04:00 UTC = 07:00 МСК, после закрытия суток
    start_date=datetime(2026, 11, 1),
    catchup=False,
    default_args=default_args,
    max_active_runs=1,
    tags=["kadr", "dbt", "clickhouse"],
) as dag:
    extract = BashOperator(
        task_id="extract_events",
        bash_command=f"cd {PROJECT} && python -m streaming_analytics.generator.run --mode demo",
        env=ENV, append_env=True,
    )
    load_raw = BashOperator(
        task_id="load_raw",
        bash_command=f"cd {PROJECT} && python -m streaming_analytics.loader --mode demo",
        env=ENV, append_env=True,
    )
    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=f"cd {PROJECT}/dbt && dbt run --profiles-dir .",
        env=ENV, append_env=True,
    )
    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=f"cd {PROJECT}/dbt && dbt test --profiles-dir .",
        env=ENV, append_env=True,
    )
    extract >> load_raw >> dbt_run >> dbt_test
