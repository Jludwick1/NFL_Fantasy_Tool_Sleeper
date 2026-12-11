import duckdb
import pandas as pd
import json

con = duckdb.connect("fantasy.duckdb")

# Load fantasy points + position + opponent
stats = con.execute("""
    SELECT 
        fp.player_id, 
        fp.season, 
        fp.week, 
        fp.fantasy_points,
        s.stats
    FROM fantasy_points fp
    JOIN weekly_stats s 
      ON fp.player_id = s.player_id 
     AND fp.season = s.season 
     AND fp.week = s.week
""").df()

expanded = pd.json_normalize(stats["stats"].apply(json.loads))

# Drop any overlapping columns from the expanded side
overlap = set(stats.columns) & set(expanded.columns)
expanded = expanded.drop(columns=list(overlap), errors="ignore")

df = pd.concat([stats.drop(columns=["stats"]), expanded], axis=1)

# Keep only needed columns
df = df[["player_id", "season", "week", "fantasy_points", "position", "opponent_team"]].dropna()

# Points allowed by defense to each position
defense_vs_pos = (
    df.groupby(["opponent_team", "position", "season"])
    .agg(
        games=("fantasy_points", "count"),
        avg_pts_allowed=("fantasy_points", "mean")
    )
    .reset_index()
)

# Add matchup rank WHILE STILL IN PANDAS
defense_vs_pos["matchup_rank"] = (
    defense_vs_pos.groupby(["position", "season"])["avg_pts_allowed"]
    .rank(ascending=False, method="min")
)

# Now write both tables from the complete DataFrame
con.execute("DROP TABLE IF EXISTS defense_vs_pos")
con.execute("DROP TABLE IF EXISTS matchup_difficulty")

con.register("defense_vs_pos_df", defense_vs_pos)
con.execute("CREATE TABLE defense_vs_pos AS SELECT * FROM defense_vs_pos_df")
con.execute("CREATE TABLE matchup_difficulty AS SELECT * FROM defense_vs_pos_df")
con.unregister("defense_vs_pos_df")

print("Matchup module complete")
print(defense_vs_pos.head(10))
# print(con.execute("DESCRIBE matchup_difficulty").df())
