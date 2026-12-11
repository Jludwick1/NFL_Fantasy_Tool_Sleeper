import nflreadpy as nfl
import duckdb

con = duckdb.connect("fantasy.duckdb")

# Players
players = nfl.load_players().to_pandas()
players = players[["gsis_id", "display_name", "position", "latest_team"]].rename(
    columns={
        "gsis_id": "player_id",
        "display_name": "full_name",
        "latest_team": "team"
    }
)
con.execute("INSERT OR REPLACE INTO players SELECT * FROM players")

# Weekly stats (last 3 seasons)
stats = nfl.load_player_stats([2023, 2024, 2025]).to_pandas()
stats = stats.dropna(subset=["player_id"])

stats["stats_json"] = stats.apply(lambda row: row.to_json(), axis=1)

con.execute("""
    INSERT OR REPLACE INTO weekly_stats 
    SELECT player_id, season, week, stats_json 
    FROM stats
""")

print("nflverse data loaded")