"""IMDb Non-Commercial Datasets (https://developer.imdb.com/non-commercial-datasets/)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import requests

IMDB_BASE = "https://datasets.imdbws.com/"
IMDB_FILES = ["title.basics.tsv.gz", "title.ratings.tsv.gz"]
KEEP_TYPES = {"movie", "tvSeries", "tvMiniSeries", "tvMovie"}


def download_imdb(dest_dir: str | Path) -> list[Path]:
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for name in IMDB_FILES:
        target = dest / name
        if not target.exists():
            with requests.get(IMDB_BASE + name, stream=True, timeout=120) as r:
                r.raise_for_status()
                with target.open("wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
        out.append(target)
    return out


def read_imdb(
    directory: str | Path,
    basics: str = "title.basics.tsv.gz",
    ratings: str = "title.ratings.tsv.gz",
    min_votes: int = 0,
) -> pd.DataFrame:
    d = Path(directory)
    b = pd.read_csv(
        d / basics, sep="\t", na_values="\\N", quoting=3, low_memory=False,
        usecols=["tconst", "titleType", "primaryTitle", "originalTitle", "startYear",
                 "runtimeMinutes", "genres"],
    )
    b = b[b["titleType"].isin(KEEP_TYPES)]
    r = pd.read_csv(d / ratings, sep="\t", na_values="\\N")
    df = b.merge(r, on="tconst", how="inner")
    if min_votes:
        df = df[df["numVotes"] >= min_votes]
    df = df.rename(columns={
        "titleType": "title_type", "primaryTitle": "primary_title",
        "originalTitle": "original_title", "startYear": "start_year",
        "runtimeMinutes": "runtime_minutes", "averageRating": "average_rating",
        "numVotes": "num_votes",
    })
    df["start_year"] = pd.to_numeric(df["start_year"], errors="coerce").astype("Int64")
    df["runtime_minutes"] = pd.to_numeric(df["runtime_minutes"], errors="coerce").astype("Int64")
    df["genres"] = df["genres"].fillna("").apply(lambda s: [g for g in s.split(",") if g])
    return df.reset_index(drop=True)
