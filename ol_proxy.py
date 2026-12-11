import nflreadpy as nfl
import pandas as pd
import numpy as np
import duckdb

con = duckdb.connect("fantasy.duckdb")

pbp = nfl.load_pbp([2023, 2024, 2025]).to_pandas()

# ----------------------------------------------------------
# 1. Run-blocking metrics (designed rushes only)
# ----------------------------------------------------------
rushes = pbp[
    (pbp["play_type"] == "run") &
    (pbp["rusher_player_id"].notna()) &
    (pbp["rush_attempt"] == 1)
].copy()

# Exclude scrambles if the column exists
if "qb_scramble" in rushes.columns:
    rushes = rushes[rushes["qb_scramble"] != 1]

rushes["success"] = (
    ((rushes["down"] == 1) & (rushes["yards_gained"] >= 4)) |
    ((rushes["down"] == 2) & (rushes["yards_gained"] >= 0.5 * rushes["ydstogo"])) |
    ((rushes["down"] >= 3) & (rushes["yards_gained"] >= rushes["ydstogo"]))
).astype(int)

run_ol = (
    rushes.groupby(["posteam", "season"])
    .agg(
        rush_plays=("epa", "count"),
        epa_per_rush=("epa", "mean"),
        success_rate=("success", "mean"),
        ypc=("yards_gained", "mean"),
    )
    .reset_index()
    .rename(columns={"posteam": "team"})
)

# ----------------------------------------------------------
# 2. Pass-protection metrics
# ----------------------------------------------------------
# Dropbacks ≈ pass attempts + sacks
passes = pbp[pbp["play_type"].isin(["pass", "qb_spike"])].copy()

# Some seasons use different sack flags
sack_col = "sack" if "sack" in passes.columns else None

pass_ol = (
    passes.groupby(["posteam", "season"])
    .agg(
        dropbacks=("epa", "count"),
        sacks=("sack", "sum") if sack_col else ("epa", "count"),  # fallback
        epa_per_dropback=("epa", "mean"),
    )
    .reset_index()
    .rename(columns={"posteam": "team"})
)

if sack_col:
    pass_ol["sack_rate"] = pass_ol["sacks"] / pass_ol["dropbacks"].clip(lower=1)
else:
    pass_ol["sack_rate"] = np.nan

# Lower sack rate = better pass protection → invert for ranking
pass_ol["pass_prot_score"] = 1 - pass_ol["sack_rate"].rank(pct=True)

# ----------------------------------------------------------
# 3. Combine into one OL factor
# ----------------------------------------------------------
ol = run_ol.merge(
    pass_ol[["team", "season", "sack_rate", "pass_prot_score", "epa_per_dropback"]],
    on=["team", "season"],
    how="left"
)

# Composite: 60% run, 40% pass protection (tunable)
ol["run_score"] = (
    0.50 * ol["epa_per_rush"].rank(pct=True) +
    0.30 * ol["success_rate"].rank(pct=True) +
    0.20 * ol["ypc"].rank(pct=True)
)

ol["ol_score"] = (
    0.60 * ol["run_score"] +
    0.40 * ol["pass_prot_score"].fillna(0.5)
)

# Mild multiplier centered at ~1.0 (roughly 0.92 – 1.08)
ol["ol_factor"] = 0.92 + (ol["ol_score"] * 0.16)

# Use most recent season as primary signal
ol_latest = ol[ol["season"] == 2025][
    ["team", "ol_factor", "epa_per_rush", "success_rate", "sack_rate", "ol_score"]
]

# Store
con.execute("DROP TABLE IF EXISTS ol_proxy")
con.register("ol_df", ol_latest)
con.execute("CREATE TABLE ol_proxy AS SELECT * FROM ol_df")
con.unregister("ol_df")

print(ol_latest.sort_values("ol_factor", ascending=False).to_string(index=False))