"""Weekly title popularity that drives what «Кадр» users watch.

Source priority:
1. Real Netflix Top 10 weekly hours (data/content/top10_global.parquet) — if the files exist.
2. Fallback: real IMDb titles (votes, year, genres) with a modelled release week and decay.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def _weeks(start: str, end: str) -> pd.DatetimeIndex:
    # Netflix weeks are Monday–Sunday and labelled by the Sunday.
    return pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="W-SUN")


def popularity_from_top10(top10: pd.DataFrame, dim_title: pd.DataFrame) -> pd.DataFrame:
    df = top10.copy()
    df["title_key"] = df["content_type"] + ":" + df["show_title"]
    pop = (df.groupby(["week", "title_key"], as_index=False)
             .agg(weight=("weekly_hours_viewed", "sum"),
                  is_english=("is_english", "first"),
                  content_type=("content_type", "first")))
    first = pop.groupby("title_key")["week"].min().rename("release_week")
    pop = pop.merge(first, on="title_key")
    rt = dim_title.set_index("title_key")["runtime_hours"] if "runtime_hours" in dim_title else None
    pop["runtime_hours"] = pop["title_key"].map(rt) if rt is not None else np.nan
    default = pd.Series(np.where(pop["content_type"] == "tv", 8.0, 1.9), index=pop.index)
    pop["runtime_hours"] = pd.to_numeric(pop["runtime_hours"], errors="coerce").fillna(default)
    pop["source"] = "netflix_top10"
    return pop


def popularity_from_imdb(imdb: pd.DataFrame, start: str, end: str, seed: int,
                         n_titles: int = 1200, half_life_weeks: float = 6.0) -> pd.DataFrame:
    """Model weekly popularity from real IMDb titles released in the period.

    Weight(week) = num_votes * 0.5 ** ((week - release_week) / half_life) for weeks after release,
    plus a small long-tail floor so catalog titles keep being watched.
    """
    rng = np.random.default_rng(seed)
    y0, y1 = pd.Timestamp(start).year - 1, pd.Timestamp(end).year
    cand = imdb[(imdb["start_year"] >= y0) & (imdb["start_year"] <= y1)].copy()
    cand = cand.nlargest(n_titles, "num_votes")
    # Non-English proxy: original title differs from the English primary title.
    cand["is_english"] = (cand["original_title"].fillna(cand["primary_title"])
                          == cand["primary_title"])
    cand["content_type"] = np.where(cand["title_type"].isin(["movie", "tvMovie"]), "movie", "tv")
    doy = rng.integers(0, 364, len(cand))
    cand["release_week"] = (pd.to_datetime(cand["start_year"].astype(int).astype(str) + "-01-01")
                            + pd.to_timedelta(doy, unit="D")).dt.to_period("W-SUN").dt.end_time
    cand["release_week"] = cand["release_week"].dt.normalize()
    weeks = _weeks(start, end)
    rows = []
    votes = cand["num_votes"].to_numpy(float)
    rel = cand["release_week"].to_numpy("datetime64[ns]")
    for w in weeks:
        age = (np.datetime64(w) - rel) / np.timedelta64(7, "D")
        weight = np.where(age >= 0, votes * (0.5 ** (age / half_life_weeks)) + votes * 0.01, 0.0)
        keep = weight > 0
        rows.append(pd.DataFrame({"week": w, "title_key": cand["tconst"].to_numpy()[keep],
                                  "weight": weight[keep]}))
    pop = pd.concat(rows, ignore_index=True)
    meta = cand.set_index("tconst")[["is_english", "content_type", "release_week",
                                     "runtime_minutes"]]
    pop = pop.join(meta, on="title_key")
    pop["runtime_hours"] = np.where(pop["content_type"] == "tv", 8.0,
                                    pop["runtime_minutes"].astype(float).fillna(110) / 60)
    pop = pop.drop(columns="runtime_minutes")
    pop["source"] = "imdb_model"
    return pop


def load_popularity(content_dir: Path, raw_imdb_dir: Path, start: str, end: str,
                    seed: int) -> pd.DataFrame:
    top10 = content_dir / "top10_global.parquet"
    if top10.exists():
        dim = pd.read_parquet(content_dir / "dim_title.parquet")
        return popularity_from_top10(pd.read_parquet(top10), dim)
    imdb_cache = content_dir / "imdb_titles.parquet"
    imdb = pd.read_parquet(imdb_cache)
    return popularity_from_imdb(imdb, start, end, seed)


def hit_weeks(pop: pd.DataFrame, top_n: int = 25) -> set[pd.Timestamp]:
    """Weeks in which one of the biggest titles of the period was released."""
    totals = pop.groupby("title_key")["weight"].sum().nlargest(top_n)
    rel = pop.drop_duplicates("title_key").set_index("title_key")["release_week"]
    return {pd.Timestamp(rel[t]).normalize() for t in totals.index}
