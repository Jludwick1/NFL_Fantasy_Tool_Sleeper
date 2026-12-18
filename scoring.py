import duckdb
import json
import pandas as pd
import nflreadpy as nfl

con = duckdb.connect("fantasy.duckdb")

# Load scoring settings
settings = con.execute("SELECT scoring_settings FROM league_settings").fetchone()[0]
scoring = json.loads(settings) if isinstance(settings, str) else settings

# Load raw weekly stats
stats = con.execute("SELECT player_id, season, week, stats FROM weekly_stats WHERE week >= 1 and week <= 18").df()
stats = stats[stats["week"].between(1, 18)]

# Load snap counts
snaps = nfl.load_snap_counts([2024, 2025]).to_pandas()
snaps = snaps[snaps["offense_snaps"] > 0][["pfr_player_id", "season", "week"]]

# Get gsis_id ↔ pfr_id mapping from nflreadpy
players_meta = nfl.load_players().to_pandas()[["gsis_id", "pfr_id"]].dropna()
players_meta = players_meta.rename(columns={"gsis_id": "player_id"})

# Map snaps to player_id
snaps = snaps.merge(
    players_meta,
    left_on="pfr_player_id",
    right_on="pfr_id",
    how="inner"
)[["player_id", "season", "week"]]

# Keep only weeks the player actually played
stats = stats.merge(snaps, on=["player_id", "season", "week"], how="inner")


# Expand stats JSON
stats_expanded = pd.json_normalize(stats["stats"].apply(json.loads))
df = pd.concat([stats[["player_id", "season", "week"]], stats_expanded], axis=1)

# --- Base scoring ---
base_map = {
    "passing_yards": "pass_yd",
    "passing_tds": "pass_td",
    "interceptions": "pass_int",
    "passing_2pt_conversions": "pass_2pt",
    "rushing_yards": "rush_yd",
    "rushing_tds": "rush_td",
    "rushing_2pt_conversions": "rush_2pt",
    "receptions": "rec",
    "receiving_yards": "rec_yd",
    "receiving_tds": "rec_td",
    "receiving_2pt_conversions": "rec_2pt",
    "fumbles_lost": "fum_lost",
}

df["fantasy_points"] = 0.0
for nfl_col, sleeper_key in base_map.items():
    if nfl_col in df.columns and sleeper_key in scoring:
        df["fantasy_points"] += df[nfl_col].fillna(0) * float(scoring[sleeper_key])

# --- Threshold bonuses only ---
def add_bonus(df, condition, points_key):
    if points_key in scoring and float(scoring.get(points_key, 0)) != 0:
        df.loc[condition, "fantasy_points"] += float(scoring[points_key])

if "rushing_yards" in df.columns:
    add_bonus(df, df["rushing_yards"] >= 100, "bonus_rush_yd_100")
    add_bonus(df, df["rushing_yards"] >= 200, "bonus_rush_yd_200")

if "receiving_yards" in df.columns:
    add_bonus(df, df["receiving_yards"] >= 100, "bonus_rec_yd_100")
    add_bonus(df, df["receiving_yards"] >= 200, "bonus_rec_yd_200")

if "passing_yards" in df.columns:
    add_bonus(df, df["passing_yards"] >= 300, "bonus_pass_yd_300")
    add_bonus(df, df["passing_yards"] >= 400, "bonus_pass_yd_400")

# Write results
con.execute("DROP TABLE IF EXISTS fantasy_points")
con.execute("""
    CREATE TABLE fantasy_points AS
    SELECT player_id, season, week, fantasy_points
    FROM df
""")

print("Full scoring complete")
print(df.head(10))