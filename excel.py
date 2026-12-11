import duckdb
from pathlib import Path
import pandas as pd

con = duckdb.connect("fantasy.duckdb", read_only=True)
df = con.execute("""
    SELECT
        rank,
        full_name,
        position,
        team,
        depth,
        position || CAST(depth AS VARCHAR) AS pos_slot,
        weighted_ppg,
        proj_ppg,
        season_proj,
        rec_share,
        rush_share,
        vorp_scarce,
        ol_factor,
        injury_risk,
        tier,
        source,
        years_exp,
        games
    FROM draft_rankings
    ORDER BY rank
""").df()

out = Path("/Users/jaredludwick/Documents/2026_draft_rankings.xlsx")

with pd.ExcelWriter(out, engine="openpyxl") as writer:
    df.to_excel(writer, index=False, sheet_name="rankings")
    ws = writer.sheets["rankings"]

    for col in ws.iter_cols(min_row=2, max_row=ws.max_row):
        header = ws.cell(1, col[0].column).value
        if header in ("rec_share", "rush_share"):
            for cell in col:
                cell.number_format = "0.0%"
        elif header in ("weighted_ppg", "proj_ppg", "vorp_scarce", "ol_factor"):
            for cell in col:
                cell.number_format = "0.00"
        elif header in ("season_proj", "injury_risk", "rank", "tier", "depth", "years_exp", "games"):
            for cell in col:
                cell.number_format = "0"

print(f"Saved {len(df)} rows → {out}")
print(df.head(15).to_string(index=False))