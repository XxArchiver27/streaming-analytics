"""Load parquet outputs into ClickHouse raw tables (idempotent: TRUNCATE + INSERT).

Usage: python -m streaming_analytics.loader [--mode full]
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

import clickhouse_connect
import pandas as pd

from streaming_analytics.config import load_settings, project_path

CONTENT_TABLES = {
    "top10_global": "netflix_top10_global",
    "top10_countries": "netflix_top10_countries",
    "dim_title": "dim_title",
}


def get_client(settings: dict | None = None):
    """ClickHouse client; CLICKHOUSE_* environment variables override settings (Docker, CI)."""
    s = (settings or load_settings())["clickhouse"]
    return clickhouse_connect.get_client(
        host=os.environ.get("CLICKHOUSE_HOST", s["host"]),
        port=int(os.environ.get("CLICKHOUSE_PORT", s["port"])),
        username=os.environ.get("CLICKHOUSE_USER", s["user"]),
        password=os.environ.get("CLICKHOUSE_PASSWORD", s["password"]))


def apply_ddl(client, ddl_path: Path | None = None) -> None:
    ddl_path = ddl_path or project_path("sql/ddl/raw.sql")
    sql = re.sub(r"--[^\n]*", "", ddl_path.read_text())
    for stmt in (s.strip() for s in sql.split(";")):
        if stmt:
            client.command(stmt)


def _prepare(df: pd.DataFrame, client, table: str) -> pd.DataFrame:
    cols = [r[0] for r in client.query(f"DESCRIBE TABLE {table}").result_rows]
    df = df[[c for c in cols if c in df.columns]].copy()
    for c in df.columns:
        if isinstance(df[c].dtype, pd.DatetimeTZDtype):
            continue
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].dt.tz_localize("UTC") if "ts" in c else df[c].dt.date
    if "genres" in df.columns:
        df["genres"] = df["genres"].apply(lambda g: list(g) if g is not None else [])
    for c in df.columns:  # pandas nullable → plain objects with None for ClickHouse
        if str(df[c].dtype) in ("Int64", "Int32", "string"):
            df[c] = df[c].astype(object).where(df[c].notna(), None)
    return df


def load_table(client, df: pd.DataFrame, table: str) -> int:
    client.command(f"TRUNCATE TABLE IF EXISTS {table}")
    df = _prepare(df, client, table)
    client.insert_df(table, df)
    return int(client.query(f"SELECT count() FROM {table}").result_rows[0][0])


def load_parquet_dir(directory: Path, mapping: dict[str, str], client, database: str = "raw"
                     ) -> dict[str, int]:
    counts = {}
    for stem, table in mapping.items():
        f = directory / f"{stem}.parquet"
        if f.exists():
            counts[table] = load_table(client, pd.read_parquet(f), f"{database}.{table}")
    return counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default=None)
    args = ap.parse_args()
    s = load_settings()
    mode = args.mode or s["mode"]
    client = get_client(s)
    apply_ddl(client)
    counts = load_parquet_dir(project_path(s["paths"]["content"]), CONTENT_TABLES, client)
    kadr = {t: f"kadr_{t}" for t in ["users", "app_events", "subscriptions", "payments", "views",
                                     "marketing_spend", "experiment_assignments"]}
    counts |= load_parquet_dir(project_path(s["paths"]["kadr"]) / mode, kadr, client)
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
