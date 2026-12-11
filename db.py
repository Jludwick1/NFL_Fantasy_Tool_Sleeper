import duckdb

con = duckdb.connect("fantasy.duckdb")

con.execute("""
CREATE TABLE IF NOT EXISTS league_settings (
    league_id VARCHAR PRIMARY KEY,
    scoring_settings JSON,
    roster_positions JSON
);

CREATE TABLE IF NOT EXISTS players (
    player_id VARCHAR PRIMARY KEY,
    full_name VARCHAR,
    position VARCHAR,
    pos_rank VARCHAR,
    team VARCHAR,
);

CREATE TABLE IF NOT EXISTS weekly_stats (
    player_id VARCHAR,
    season INTEGER,
    week INTEGER,
    stats JSON,
    PRIMARY KEY (player_id, season, week)
);

CREATE TABLE IF NOT EXISTS teams (
    team VARCHAR PRIMARY KEY,
    full_name VARCHAR
);
""")
print("Schema ready")