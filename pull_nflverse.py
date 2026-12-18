import nflreadpy as nfl
import duckdb

con = duckdb.connect("fantasy.duckdb")

# Players
raw_players = nfl.load_players().to_pandas()

players = raw_players[["gsis_id", "display_name", "position", "latest_team"]].rename(
    columns={
        "gsis_id": "player_id",
        "display_name": "full_name",
        "latest_team": "team"
    }
)
con.execute("INSERT OR REPLACE INTO players SELECT * FROM players")

player_id_map = raw_players[["gsis_id", "pfr_id"]].dropna().rename(columns={"gsis_id": "player_id"})
con.execute("CREATE OR REPLACE TABLE player_id_map AS SELECT * FROM player_id_map")

# Weekly stats (last 3 seasons)
stats = nfl.load_player_stats([2023, 2024, 2025]).to_pandas()
stats = stats.dropna(subset=["player_id"])

stats["stats_json"] = stats.apply(lambda row: row.to_json(), axis=1)

con.execute("""
    INSERT OR REPLACE INTO weekly_stats 
    SELECT player_id, season, week, stats_json 
    FROM stats
""")

snaps = nfl.load_snap_counts([2023, 2024, 2025]).to_pandas()
snaps = snaps[["pfr_player_id", "season", "week", "offense_snaps"]]
con.execute("CREATE OR REPLACE TABLE snap_counts AS SELECT * FROM snaps")


print("nflverse data loaded")