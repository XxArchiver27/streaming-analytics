"""Build the content layer: Netflix Top 10 (+ engagement reports) matched to IMDb.

Usage: python -m streaming_analytics.ingestion.run
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from streaming_analytics.config import load_settings, project_path
from streaming_analytics.ingestion.imdb import download_imdb, read_imdb
from streaming_analytics.ingestion.matching import match_titles
from streaming_analytics.ingestion.netflix import (
    read_engagement_reports,
    read_top10_countries,
    read_top10_global,
)


def build_content(raw_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    imdb_dir = raw_dir / "imdb"
    download_imdb(imdb_dir)
    imdb = read_imdb(imdb_dir, min_votes=1000)
    imdb.to_parquet(out_dir / "imdb_titles.parquet", index=False)
    stats: dict = {"imdb_titles": int(len(imdb))}

    nf_dir = raw_dir / "netflix"
    g_path = nf_dir / "all-weeks-global.tsv"
    if not g_path.exists():
        stats["netflix"] = "missing — generator falls back to IMDb popularity"
        return stats

    g = read_top10_global(g_path)
    matched = match_titles(g, imdb)
    titles = matched.drop_duplicates(["show_title", "content_type"])
    stats["match_rate"] = round(float(titles["tconst"].notna().mean()), 4)
    stats["weeks"] = int(g["week"].nunique())
    stats["titles"] = int(len(titles))

    lifecycle = (g.groupby(["show_title", "content_type"], as_index=False)
                   .agg(is_english=("is_english", "first"), runtime_hours=("runtime", "median")))
    dim = titles[["show_title", "content_type", "tconst", "match_method"]].merge(
        lifecycle, on=["show_title", "content_type"])
    dim = dim.merge(
        imdb[["tconst", "title_type", "start_year", "genres", "average_rating", "num_votes"]],
        on="tconst", how="left")
    dim.insert(0, "title_key", dim["content_type"] + ":" + dim["show_title"])
    dim["genres"] = dim["genres"].apply(lambda x: list(x) if isinstance(x, (list, tuple)) else [])
    dim.to_parquet(out_dir / "dim_title.parquet", index=False)
    g.to_parquet(out_dir / "top10_global.parquet", index=False)

    c_path = nf_dir / "all-weeks-countries.tsv"
    if c_path.exists():
        c = read_top10_countries(c_path)
        c.to_parquet(out_dir / "top10_countries.parquet", index=False)
        stats["countries"] = int(c["country_iso2"].nunique())
    mp = nf_dir / "most-popular.tsv"
    if mp.exists():
        pd.read_csv(mp, sep="\t", na_values=["N/A"]).to_parquet(
            out_dir / "most_popular.parquet", index=False)
    eng = read_engagement_reports(nf_dir / "engagement")
    if not eng.empty:
        eng.to_parquet(out_dir / "engagement.parquet", index=False)
        stats["engagement_rows"] = int(len(eng))
    return stats


def main() -> None:
    s = load_settings()
    stats = build_content(project_path(s["paths"]["raw"]), project_path(s["paths"]["content"]))
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
