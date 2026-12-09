from pathlib import Path

import pandas as pd
import pytest

from streaming_analytics.ingestion.imdb import read_imdb
from streaming_analytics.ingestion.matching import match_titles, normalize_title
from streaming_analytics.ingestion.netflix import (
    read_engagement_reports,
    read_top10_countries,
    read_top10_global,
)

FIX = Path(__file__).parent / "fixtures"


def test_read_top10_global_columns_and_types():
    df = read_top10_global(FIX / "all_weeks_global_sample.tsv")
    assert list(df.columns) == [
        "week", "category", "weekly_rank", "show_title", "season_title",
        "weekly_hours_viewed", "weekly_views", "runtime",
        "cumulative_weeks_in_top_10", "is_english", "content_type",
    ]
    assert len(df) == 7
    assert pd.api.types.is_datetime64_any_dtype(df["week"])
    row = df[df["show_title"] == "Fool Me Once"].iloc[0]
    assert row["content_type"] == "tv" and bool(row["is_english"]) is True
    snow = df[(df["show_title"] == "Society of the Snow") & (df["category"] == "Films (Non-English)")]
    assert snow.iloc[0]["content_type"] == "movie" and bool(snow.iloc[0]["is_english"]) is False
    assert df["season_title"].isna().sum() == 3  # "N/A" -> NaN


def test_read_top10_global_missing_column_raises(tmp_path):
    bad = tmp_path / "bad.tsv"
    bad.write_text("week\tcategory\tweekly_rank\n2024-01-07\tTV (English)\t1\n")
    with pytest.raises(ValueError, match="show_title"):
        read_top10_global(bad)


def test_read_top10_countries():
    df = read_top10_countries(FIX / "all_weeks_countries_sample.tsv")
    assert {"country_iso2", "country_name", "week", "content_type"} <= set(df.columns)
    assert set(df["content_type"]) == {"movie", "tv"}
    assert len(df) == 4


def test_engagement_reports_empty_dir(tmp_path):
    df = read_engagement_reports(tmp_path)
    assert df.empty
    assert "hours_viewed" in df.columns


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Stranger Things: Season 4", "stranger things"),
        ("Fool Me Once: Limited Series", "fool me once"),
        ("Society of the Snow", "society of the snow"),
        ("Pokémon: Part 2", "pokemon"),
        ("오징어 게임", "오징어 게임"),
        ("  The   Crown ", "the crown"),
    ],
)
def test_normalize_title(raw, expected):
    assert normalize_title(raw) == expected


def test_read_imdb_filters_types_and_joins_ratings():
    df = read_imdb(FIX, basics="imdb_basics_sample.tsv", ratings="imdb_ratings_sample.tsv")
    assert "tt0000002" not in set(df["tconst"])  # short filtered out
    st = df.set_index("tconst").loc["tt4574334"]
    assert st["genres"] == ["Drama", "Fantasy", "Horror"]
    assert st["num_votes"] == 1400000


def test_match_titles_prefers_year_then_votes():
    nf = read_top10_global(FIX / "all_weeks_global_sample.tsv")
    imdb = read_imdb(FIX, basics="imdb_basics_sample.tsv", ratings="imdb_ratings_sample.tsv")
    m = match_titles(nf, imdb)
    by_title = m.drop_duplicates("show_title").set_index("show_title")
    assert by_title.loc["Lift", "tconst"] == "tt14371926"  # most votes, not the 1990 film
    assert by_title.loc["Stranger Things", "tconst"] == "tt4574334"
    assert by_title.loc["Squid Game: The Challenge", "match_method"] == "none"
    rate = m.drop_duplicates("show_title")["tconst"].notna().mean()
    assert rate == pytest.approx(4 / 5)


def test_match_titles_second_pass_prefix_and_country_suffix():
    nf = pd.DataFrame({
        "show_title": ["Glass Onion: A Knives Out Mystery", "Rosario Tijeras (Mexico)"],
        "content_type": ["movie", "tv"],
        "week": pd.to_datetime(["2022-12-25", "2023-01-01"]),
    })
    imdb = pd.DataFrame({
        "tconst": ["tt11564570", "tt7080372"],
        "title_type": ["movie", "tvSeries"],
        "primary_title": ["Glass Onion", "Rosario Tijeras"],
        "original_title": ["Glass Onion", "Rosario Tijeras"],
        "start_year": pd.array([2022, 2016], dtype="Int64"),
        "num_votes": [500000, 3000],
    })
    m = match_titles(nf, imdb).set_index("show_title")
    assert m.loc["Glass Onion: A Knives Out Mystery", "tconst"] == "tt11564570"
    assert m.loc["Glass Onion: A Knives Out Mystery", "match_method"] == "prefix"
    assert m.loc["Rosario Tijeras (Mexico)", "tconst"] == "tt7080372"
