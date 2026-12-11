import requests
import duckdb
import json

LEAGUE_ID = 1388206560991248384

con = duckdb.connect("fantasy.duckdb")
r = requests.get(f"https://api.sleeper.app/v1/league/{LEAGUE_ID}")
data = r.json()

con.execute(
    "INSERT OR REPLACE INTO league_settings VALUES (?, ?, ?)",
    [LEAGUE_ID, json.dumps(data["scoring_settings"]), json.dumps(data["roster_positions"])]
)
print("League settings loaded")