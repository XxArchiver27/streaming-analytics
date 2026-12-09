"""Build a tiny content layer from test fixtures (CI has no Netflix/IMDb downloads)."""

from pathlib import Path

import pandas as pd

from streaming_analytics.config import project_path
from streaming_analytics.ingestion.imdb import read_imdb
from streaming_analytics.ingestion.matching import match_titles
from streaming_analytics.ingestion.netflix import read_top10_countries, read_top10_global

FIX = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
out = project_path("data/content")
out.mkdir(parents=True, exist_ok=True)

g = read_top10_global(FIX / "all_weeks_global_sample.tsv")
imdb = read_imdb(FIX, basics="imdb_basics_sample.tsv", ratings="imdb_ratings_sample.tsv")
m = match_titles(g, imdb).drop_duplicates(["show_title", "content_type"])
dim = m[["show_title", "content_type", "tconst", "match_method", "is_english"]].copy()
dim.insert(0, "title_key", dim["content_type"] + ":" + dim["show_title"])
dim["runtime_hours"] = pd.to_numeric(m["runtime"], errors="coerce").to_numpy()
dim = dim.merge(imdb[["tconst", "title_type", "start_year", "genres", "average_rating",
                      "num_votes"]], on="tconst", how="left")
dim["genres"] = dim["genres"].apply(lambda x: list(x) if isinstance(x, (list, tuple)) else [])
g.to_parquet(out / "top10_global.parquet", index=False)
read_top10_countries(FIX / "all_weeks_countries_sample.tsv").to_parquet(
    out / "top10_countries.parquet", index=False)
dim.to_parquet(out / "dim_title.parquet", index=False)
print(f"content from fixtures: {len(g)} rows, {len(dim)} titles")
