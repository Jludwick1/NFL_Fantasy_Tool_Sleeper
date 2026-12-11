import nflreadpy as nfl
import duckdb
import pandas as pd

con = duckdb.connect("fantasy.duckdb")

print("Loading players from nflreadpy...")
players = nfl.load_players().to_pandas()
print(f"Loaded {len(players)} rows")
print("Columns:", players.columns.tolist()[:10])

players = players[["gsis_id", "display_name", "position", "latest_team"]].rename(
    columns={
        "gsis_id": "player_id",
        "display_name": "full_name",
        "latest_team": "team"
    }
)

print("Sample:")
print(players.head(3))

con.execute("DELETE FROM players")
con.register("players_df", players)
con.execute("INSERT INTO players SELECT * FROM players_df")
print("Insert complete. Count now:", con.execute("SELECT COUNT(*) FROM players").fetchone()[0])