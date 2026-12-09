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


_PAREN = re.compile(r"\s*\([^)]*\)\s*$")


def normalize_title(s: str) -> str:
    """Lowercase, drop season/part suffixes and accents, collapse whitespace."""
    s = _SUFFIX.sub("", str(s))
    s = _PAREN.sub("", s)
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
    best = best.copy()
    best["match_method"] = "none"
    best.loc[best["tconst"].notna() & best["year_ok"], "match_method"] = "exact_year"
    best.loc[best["tconst"].notna() & ~best["year_ok"], "match_method"] = "exact"
    best = best[["show_title", "content_type", "tconst", "match_method"]]

    # Second pass for the unmatched: the part before ':' («Glass Onion: A Knives Out Mystery»).
    # Riskier, so the IMDb start year must be the Netflix debut year or the year before.
    todo = best[best["match_method"] == "none"][["show_title", "content_type"]]
    todo = todo.merge(titles[["show_title", "content_type", "first_week"]],
                      on=["show_title", "content_type"])
    todo = todo[todo["show_title"].str.contains(":")]
    if len(todo):
        todo["norm"] = todo["show_title"].str.split(":").str[0].map(normalize_title)
        c2 = todo.merge(imdb[["norm", "kind", "tconst", "start_year", "num_votes"]],
                        left_on=["norm", "content_type"], right_on=["norm", "kind"])
        fy = c2["first_week"].dt.year
        sy = c2["start_year"].astype("float")
        c2 = c2[(sy >= fy - 1) & (sy <= fy)].sort_values("num_votes", ascending=False)
        c2 = c2.drop_duplicates(["show_title", "content_type"]).set_index(
            ["show_title", "content_type"])
        key = best.set_index(["show_title", "content_type"]).index
        hit = key.isin(c2.index)
        best.loc[hit, "tconst"] = c2.loc[key[hit], "tconst"].to_numpy()
        best.loc[hit, "match_method"] = "prefix"
    return netflix_df.merge(best, on=["show_title", "content_type"], how="left")
