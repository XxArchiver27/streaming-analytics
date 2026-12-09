"""Weekly refresh of real content data: Netflix Top 10 (published on Tuesdays) + IMDb.

Netflix TSV files are placed into data/raw/netflix by a manual or scheduled download
(netflix.com may be unavailable from some networks); the DAG validates and rebuilds marts.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.sensors.filesystem import FileSensor

PROJECT = "/opt/project"
ENV = {"CLICKHOUSE_HOST": "clickhouse", "PYTHONPATH": f"{PROJECT}/src"}

with DAG(
    dag_id="netflix_weekly",
    description="Netflix Top 10 + IMDb → content marts",
    schedule="0 12 * * 2",  # вторник, после публикации Netflix Top 10
    start_date=datetime(2026, 11, 1),
    catchup=False,
    default_args={"owner": "analytics", "retries": 1, "retry_delay": timedelta(hours=1)},
    tags=["netflix", "imdb", "content"],
) as dag:
    wait_files = FileSensor(
        task_id="wait_for_netflix_tsv",
        filepath=f"{PROJECT}/data/raw/netflix/all-weeks-global.tsv",
        fs_conn_id="fs_default", poke_interval=600, timeout=6 * 3600, mode="reschedule",
    )
    build_content = BashOperator(
        task_id="build_content",
        bash_command=f"cd {PROJECT} && python -m streaming_analytics.ingestion.run",
        env=ENV, append_env=True,
    )
    load_raw = BashOperator(
        task_id="load_raw",
        bash_command=f"cd {PROJECT} && python -m streaming_analytics.loader --mode demo",
        env=ENV, append_env=True,
    )
    dbt_content = BashOperator(
        task_id="dbt_build_content",
        bash_command=(f"cd {PROJECT}/dbt && dbt build --profiles-dir . "
                      "--select +fct_title_lifecycle +fct_title_country dim_title"),
        env=ENV, append_env=True,
    )
    wait_files >> build_content >> load_raw >> dbt_content
