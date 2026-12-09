from pathlib import Path

import pytest

from streaming_analytics.ingestion.netflix import read_top10_global

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def client():
    from streaming_analytics.loader import apply_ddl, get_client
    try:
        c = get_client()
        c.command("SELECT 1")
    except Exception:  # noqa: BLE001
        pytest.skip("ClickHouse is not running")
    c.command("CREATE DATABASE IF NOT EXISTS raw_test")
    apply_ddl(c)
    c.command("DROP TABLE IF EXISTS raw_test.netflix_top10_global")
    c.command("CREATE TABLE raw_test.netflix_top10_global AS raw.netflix_top10_global")
    yield c
    c.command("DROP DATABASE IF EXISTS raw_test")


@pytest.mark.clickhouse
def test_reload_is_idempotent(client, tmp_path):
    from streaming_analytics.loader import load_parquet_dir
    read_top10_global(FIX / "all_weeks_global_sample.tsv").to_parquet(tmp_path / "g.parquet")
    m = {"g": "netflix_top10_global"}
    first = load_parquet_dir(tmp_path, m, client, database="raw_test")
    second = load_parquet_dir(tmp_path, m, client, database="raw_test")
    assert first == second == {"netflix_top10_global": 7}
