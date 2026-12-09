"""Generate «Кадр» tables into data/kadr/<mode>/.

Usage: python -m streaming_analytics.generator.run --mode demo
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from streaming_analytics.config import load_settings, project_path
from streaming_analytics.generator import simulate as sim
from streaming_analytics.generator.content import hit_weeks, load_popularity

TABLES = ["users", "app_events", "subscriptions", "payments", "views", "marketing_spend",
          "experiment_assignments"]


def generate(settings: dict, content_dir: Path, out_dir: Path, mode: str | None = None,
             params_path: Path | None = None, effects_path: Path | None = None,
             n_users: int | None = None) -> dict[str, int]:
    mode = mode or settings["mode"]
    params = yaml.safe_load((params_path or project_path("generator/params.yaml")).read_text())
    effects = yaml.safe_load((effects_path or project_path("generator/effects.yaml")).read_text())
    w = sim.World(params=params, effects=effects,
                  start=pd.Timestamp(settings["start_date"]),
                  end=pd.Timestamp(settings["end_date"]),
                  rng=np.random.default_rng(settings["seed"]))
    pop = load_popularity(content_dir, project_path("data/raw/imdb"),
                          settings["start_date"], settings["end_date"], settings["seed"])
    users = sim.simulate_users(w, n_users or settings["n_users"][mode], hit_weeks(pop))
    assignments = sim.assign_experiment(w, users)
    funnel = sim.simulate_funnel(w, users, assignments)
    subs, pays = sim.simulate_subscriptions(w, users, funnel)
    views = sim.simulate_views(w, users, subs, pop)
    events = sim.build_app_events(w, users, funnel, views)
    marketing = sim.simulate_marketing(w, users)

    out = {
        "users": users[["user_id", "install_ts", "platform", "region", "channel", "app_version",
                        "pre_install_visits"]],
        "app_events": events,
        "subscriptions": subs,
        "payments": pays,
        "views": views[~views["_failed_play"]].drop(columns="_failed_play"),
        "marketing_spend": marketing,
        "experiment_assignments": assignments,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name in TABLES:
        out[name].to_parquet(out_dir / f"{name}.parquet", index=False)
        counts[name] = int(len(out[name]))
    (out_dir / "_meta.json").write_text(json.dumps(
        {"mode": mode, "seed": settings["seed"], "popularity_source": pop["source"].iloc[0],
         "rows": counts}, ensure_ascii=False, indent=2))
    return counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default=None)
    args = ap.parse_args()
    s = load_settings()
    mode = args.mode or s["mode"]
    counts = generate(s, project_path(s["paths"]["content"]),
                      project_path(s["paths"]["kadr"]) / mode, mode=mode)
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
