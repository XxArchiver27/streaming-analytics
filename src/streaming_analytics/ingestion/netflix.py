"""Parsers for the official Netflix Top 10 TSV exports and «What We Watched» reports.

Files are downloaded manually from https://www.netflix.com/tudum/top10 (Downloads → Lists → TSV)
and placed into data/raw/netflix/.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

GLOBAL_REQUIRED = [
    "week", "category", "weekly_rank", "show_title", "season_title",
    "weekly_hours_viewed", "cumulative_weeks_in_top_10",
]
COUNTRIES_REQUIRED = [
    "country_name", "country_iso2", "week", "category", "weekly_rank",
    "show_title", "season_title", "cumulative_weeks_in_top_10",
]
GLOBAL_COLUMNS = [
    "week", "category", "weekly_rank", "show_title", "season_title",
    "weekly_hours_viewed", "weekly_views", "runtime",
    "cumulative_weeks_in_top_10", "is_english", "content_type",
]
ENGAGEMENT_COLUMNS = [
    "period", "title", "available_globally", "release_date", "hours_viewed", "views", "runtime",
]


def _check_columns(df: pd.DataFrame, required: list[str], path: Path) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: missing required columns {missing}; got {list(df.columns)}")


def _content_type(category: pd.Series) -> pd.Series:
    cat = category.str.lower()
    return pd.Series(
        ["tv" if c.startswith("tv") else "movie" for c in cat], index=category.index
    )


def read_top10_global(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    df = pd.read_csv(path, sep="\t", na_values=["N/A", ""], keep_default_na=True)
    _check_columns(df, GLOBAL_REQUIRED, path)
    for col in ("weekly_views", "runtime"):
        if col not in df.columns:
            df[col] = pd.NA
    df["week"] = pd.to_datetime(df["week"])
    df["weekly_rank"] = df["weekly_rank"].astype(int)
    df["cumulative_weeks_in_top_10"] = df["cumulative_weeks_in_top_10"].astype(int)
    for col in ("weekly_hours_viewed", "weekly_views", "runtime"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    df["is_english"] = ~df["category"].str.contains("Non-English", case=False)
    df["content_type"] = _content_type(df["category"])
    return df[GLOBAL_COLUMNS].reset_index(drop=True)


def read_top10_countries(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    df = pd.read_csv(path, sep="\t", na_values=["N/A", ""], keep_default_na=False)
    _check_columns(df, COUNTRIES_REQUIRED, path)
    df["week"] = pd.to_datetime(df["week"])
    df["weekly_rank"] = df["weekly_rank"].astype(int)
    df["cumulative_weeks_in_top_10"] = df["cumulative_weeks_in_top_10"].astype(int)
    df["content_type"] = _content_type(df["category"])
    return df[COUNTRIES_REQUIRED + ["content_type"]].reset_index(drop=True)


_ENGAGEMENT_RENAME = {
    "Title": "title",
    "Available Globally?": "available_globally",
    "Release Date": "release_date",
    "Hours Viewed": "hours_viewed",
    "Views": "views",
    "Runtime": "runtime",
}


def read_engagement_reports(directory: str | Path) -> pd.DataFrame:
    """Read «What We Watched» Excel reports if present; otherwise return an empty frame."""
    directory = Path(directory)
    frames = []
    for f in sorted(directory.glob("*.xlsx")) if directory.exists() else []:
        sheets = pd.read_excel(f, sheet_name=None, header=None)
        for _, raw in sheets.items():
            header_row = raw.index[raw.iloc[:, :6].astype(str).apply(
                lambda r: r.str.contains("Hours Viewed").any(), axis=1)]
            if len(header_row) == 0:
                continue
            h = header_row[0]
            sheet = raw.iloc[h + 1:].copy()
            sheet.columns = raw.iloc[h].astype(str).str.strip()
            sheet = sheet.rename(columns=_ENGAGEMENT_RENAME)
            keep = [c for c in ENGAGEMENT_COLUMNS if c in sheet.columns]
            sheet = sheet[keep].dropna(subset=["title"])
            sheet["period"] = f.stem
            frames.append(sheet)
    if not frames:
        return pd.DataFrame(columns=ENGAGEMENT_COLUMNS)
    out = pd.concat(frames, ignore_index=True)
    for c in ENGAGEMENT_COLUMNS:
        if c not in out.columns:
            out[c] = pd.NA
    out["hours_viewed"] = pd.to_numeric(out["hours_viewed"], errors="coerce")
    out["views"] = pd.to_numeric(out["views"], errors="coerce")
    return out[ENGAGEMENT_COLUMNS]
