"""Match Netflix titles to IMDb records."""

from __future__ import annotations

import re
import unicodedata

import pandas as pd

_SUFFIX = re.compile(
    r"\s*[:\-–]\s*(season|series|part|volume|vol\.?|book|chapter|collection)\s*\d+.*$"
    r"|\s*[:\-–]\s*limited series.*$"
    r"|\s*\((season|series|part|volume)\s*\d+\)\s*$",
    flags=re.IGNORECASE,
)


def normalize_title(s: str) -> str:
    """Lowercase, drop season/part suffixes and accents, collapse whitespace."""
    s = _SUFFIX.sub("", str(s))
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = unicodedata.normalize("NFC", s).lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_titles(netflix_df: pd.DataFrame, imdb_df: pd.DataFrame) -> pd.DataFrame:
    """Attach tconst to each Netflix row.

    Candidates share the normalized title and the content type (movie vs series). Among them a
    title whose start year is within 2 years before the first Netflix week wins (exact_year);
    otherwise the most-voted candidate (exact). No candidate → match_method='none'.
    """
    imdb = imdb_df.copy()
    imdb["norm"] = imdb["primary_title"].map(normalize_title)
    orig = imdb[imdb["original_title"].notna()].copy() if "original_title" in imdb else imdb.iloc[:0]
    if len(orig):
        orig["norm"] = orig["original_title"].map(normalize_title)
        imdb = pd.concat([imdb, orig]).drop_duplicates(["tconst", "norm"])
    imdb["kind"] = imdb["title_type"].map(
        lambda t: "movie" if t in ("movie", "tvMovie") else "tv")

    titles = (
        netflix_df.groupby(["show_title", "content_type"], as_index=False)["week"].min()
        .rename(columns={"week": "first_week"})
    )
    titles["norm"] = titles["show_title"].map(normalize_title)
    cand = titles.merge(
        imdb[["norm", "kind", "tconst", "start_year", "num_votes"]],
        left_on=["norm", "content_type"], right_on=["norm", "kind"], how="left",
    )
    first_year = cand["first_week"].dt.year
    cand["year_ok"] = (cand["start_year"].notna()
                       & (cand["start_year"].astype("float") >= first_year - 2)
                       & (cand["start_year"].astype("float") <= first_year))
    cand = cand.sort_values(["show_title", "year_ok", "num_votes"], ascending=[True, False, False])
    best = cand.drop_duplicates(["show_title", "content_type"])
    best["match_method"] = "none"
    best.loc[best["tconst"].notna() & best["year_ok"], "match_method"] = "exact_year"
    best.loc[best["tconst"].notna() & ~best["year_ok"], "match_method"] = "exact"
    best = best[["show_title", "content_type", "tconst", "match_method"]]
    return netflix_df.merge(best, on=["show_title", "content_type"], how="left")
