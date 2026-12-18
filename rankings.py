import duckdb
import pandas as pd
import numpy as np
import nflreadpy as nfl
from pathlib import Path

OL_PATH = Path(__file__).parent / "data" / "pff_ol_rankings_2026.csv"
con = duckdb.connect("fantasy.duckdb")

# ============================================================
# Depth chart helpers
# ============================================================
def normalize_depth_charts(df: pd.DataFrame, seasons: list[int] | None = None) -> pd.DataFrame:
    """Normalize nflverse depth charts across the 2024→2025 schema change."""
    parts = []

    if {"pos_rank", "pos_abb", "gsis_id"}.issubset(df.columns):
        cols = ["gsis_id", "pos_rank", "pos_abb"]
        for c in ["pos_slot", "team", "dt", "season"]:
            if c in df.columns:
                cols.append(c)
        new = df.loc[df["pos_rank"].notna() & df["pos_abb"].notna(), cols].copy()
        new = new.rename(columns={"pos_abb": "position"})
        if "season" not in new.columns and "dt" in new.columns:
            new["season"] = pd.to_datetime(new["dt"]).dt.year
        sort_cols = [c for c in ["dt", "season"] if c in new.columns]
        group_cols = ["gsis_id"] + (["season"] if "season" in new.columns else [])
        if sort_cols:
            new = new.sort_values(sort_cols)
        new = new.groupby(group_cols, as_index=False).last()
        if "dt" in new.columns:
            new = new.drop(columns=["dt"])
        parts.append(new)

    if {"depth_team", "gsis_id"}.issubset(df.columns):
        cols = ["gsis_id", "depth_team"]
        for c in ["position", "season", "week", "club_code", "team"]:
            if c in df.columns:
                cols.append(c)
        old = df.loc[df["depth_team"].notna(), cols].copy()
        old = old.rename(columns={"depth_team": "pos_rank"})
        if "club_code" in old.columns and "team" not in old.columns:
            old = old.rename(columns={"club_code": "team"})
        if "week" in old.columns and "season" in old.columns:
            old = (
                old.sort_values(["season", "week"])
                .groupby(["gsis_id", "season"], as_index=False)
                .last()
                .drop(columns=["week"])
            )
        elif "season" in old.columns:
            old = old.groupby(["gsis_id", "season"], as_index=False).last()
        parts.append(old)

    if not parts:
        return pd.DataFrame(columns=["gsis_id", "season", "team", "position", "pos_slot", "pos_rank"])

    out = pd.concat(parts, ignore_index=True)
    out["pos_rank"] = pd.to_numeric(out["pos_rank"], errors="coerce")
    out = out.dropna(subset=["gsis_id", "pos_rank"])
    out["pos_rank"] = out["pos_rank"].astype(int).clip(1, 6)
    if "pos_slot" in out.columns:
        out["pos_slot"] = pd.to_numeric(out["pos_slot"], errors="coerce")
    if seasons is not None and "season" in out.columns:
        out = out[out["season"].isin(seasons)]
    keep = [c for c in ["gsis_id", "season", "team", "position", "pos_slot", "pos_rank"] if c in out.columns]
    return out[keep].drop_duplicates().reset_index(drop=True)


def depth_within_position(depth_df: pd.DataFrame) -> pd.DataFrame:
    """Collapse to depth 1–4 within team+position."""
    d = depth_df.copy()
    if "team" not in d.columns:
        d["depth"] = (
            pd.to_numeric(d["pos_rank"], errors="coerce")
            .fillna(4)
            .clip(1, 4)
            .astype(int)
        )
        return d

    sort_cols = ["pos_rank"] + (["pos_slot"] if "pos_slot" in d.columns else [])
    d = d.sort_values(sort_cols)
    d["depth"] = (
        d.groupby(["team", "position"])["pos_rank"]
        .rank(method="first")
        .fillna(4)
        .clip(1, 4)
        .astype(int)
    )
    return d


# ============================================================
# Opportunity shares — team-wide pools (not position-siloed)
# ============================================================
def build_opportunity_shares(seasons: list[int] = [2025]) -> pd.DataFrame:
    """
    rec_share  = targets / team targets  (WR+TE+RB share one pool)
    rush_share = carries / team carries  (RB+QB+occasional WR share one pool)
    """
    stats = nfl.load_player_stats(seasons).to_pandas()
    team_col = "team" if "team" in stats.columns else "recent_team"
    stats = stats[stats["position"].isin(["QB", "RB", "WR", "TE"])].copy()
    stats = stats.rename(columns={team_col: "team"})

    totals = (
        stats.groupby(["player_id", "season", "team", "position"], as_index=False)
        .agg(
            targets=("targets", "sum"),
            carries=("carries", "sum"),
        )
    )

    totals["team_targets"] = totals.groupby(["season", "team"])["targets"].transform("sum")
    totals["team_carries"] = totals.groupby(["season", "team"])["carries"].transform("sum")

    totals["rec_share"] = np.where(
        totals["team_targets"] > 0,
        totals["targets"] / totals["team_targets"],
        np.nan,
    )
    totals["rush_share"] = np.where(
        totals["team_carries"] > 0,
        totals["carries"] / totals["team_carries"],
        np.nan,
    )

    # Prefer most recent season
    totals = totals.sort_values(["season", "targets", "carries"], ascending=[False, False, False])
    out = totals.groupby("player_id", as_index=False).first()
    return out[["player_id", "rec_share", "rush_share"]]


# ============================================================
# OL factor (asymmetric — no boost for good lines)
# ============================================================
ol = pd.read_csv(OL_PATH)

def ol_factor_from_rank(rank: int) -> float:
    if rank <= 10:
        return 1.00
    if rank <= 20:
        return 0.98
    if rank <= 26:
        return 0.96
    return 0.93

ol["ol_factor"] = ol["rank"].apply(ol_factor_from_rank)
ol_map = ol.set_index("team_abbr")["ol_factor"].to_dict()

TEAM_ALIASES = {
    "LA": "LAR", "LAR": "LAR",
    "LV": "LV", "LVR": "LV",
    "TB": "TB", "TAM": "TB",
    "WSH": "WAS", "WAS": "WAS",
    "JAC": "JAX", "JAX": "JAX",
}

def map_ol_team(team: str) -> str:
    if team is None or (isinstance(team, float) and np.isnan(team)):
        return team
    t = str(team).upper()
    return TEAM_ALIASES.get(t, t)


# ============================================================
# 1. Active 2026 players
# ============================================================
rosters = nfl.load_rosters([2026]).to_pandas()
active_ids = set(rosters.loc[rosters["status"] == "ACT", "gsis_id"].dropna())

# ============================================================
# 2. Historical fantasy points (primary signal)
# ============================================================
df = con.execute("""
    SELECT fp.player_id, p.full_name, p.position, p.team,
           fp.season, fp.week, fp.fantasy_points
    FROM fct_player_fantasy_points fp
    JOIN players p ON fp.player_id = p.player_id
    WHERE fp.season IN (2023, 2024, 2025)
      AND p.position IN ('QB', 'RB', 'WR', 'TE')
""").df()
df = df[df["player_id"].isin(active_ids)]

weights = {2023: 0.2, 2024: 0.3, 2025: 0.5}
df["weight"] = df["season"].map(weights)

agg = (
    df.groupby(["player_id", "full_name", "position", "team"])
    .apply(lambda x: pd.Series({
        "weighted_ppg": np.average(x["fantasy_points"], weights=x["weight"]),
        "games": len(x),
    }), include_groups=False)
    .reset_index()
)

players_meta = nfl.load_players().to_pandas()[["gsis_id", "years_of_experience"]]
exp_map = players_meta.set_index("gsis_id")["years_of_experience"].to_dict()
agg["years_exp"] = agg["player_id"].map(exp_map).fillna(4)

# ============================================================
# 3. Depth (single role adjustment for PPG)
# ============================================================
depth_raw = nfl.load_depth_charts([2026]).to_pandas()
depth = normalize_depth_charts(depth_raw)
depth = depth[depth["position"].isin(["QB", "RB", "WR", "TE"])]
depth = depth_within_position(depth)
depth = depth.sort_values("depth").groupby("gsis_id", as_index=False).first()
depth_map = depth.set_index("gsis_id")["depth"].to_dict()
agg["depth"] = agg["player_id"].map(depth_map).fillna(3).clip(1, 4).astype(int)

# ============================================================
# 4. rec_share / rush_share (diagnostic only)
# ============================================================
shares = build_opportunity_shares([2025])
agg = agg.merge(shares, on="player_id", how="left")

# Hide noise on the board
agg.loc[agg["rec_share"].fillna(0) < 0.03, "rec_share"] = np.nan
agg.loc[agg["rush_share"].fillna(0) < 0.03, "rush_share"] = np.nan

# ============================================================
# 5. Projected PPG = weighted_ppg × depth factor
# ============================================================
def project_ppg(row):
    ppg = float(row["weighted_ppg"])
    depth = int(row.get("depth", 3))
    exp = row.get("years_exp", 99)
    pos = row["position"]

    if depth == 1:
        ppg *= 1.03
    elif depth == 2:
        ppg *= 0.92
    else:
        ppg *= 0.70

    if exp <= 2 and depth == 1 and row["games"] < 12:
        floor = {"RB": 13.0, "WR": 11.0, "TE": 8.0, "QB": 14.0}.get(pos, 10.0)
        ppg = max(ppg, floor)
    return ppg

agg["proj_ppg"] = agg.apply(project_ppg, axis=1)

# ============================================================
# 5b. OL factor (RB only) — BEFORE VORP
# ============================================================
agg["ol_factor"] = agg["team"].map(map_ol_team).map(ol_map).fillna(1.0)
rb_mask = agg["position"] == "RB"
agg.loc[rb_mask, "proj_ppg"] *= agg.loc[rb_mask, "ol_factor"]
agg["season_proj"] = (agg["proj_ppg"] * 17).round(1)

# ============================================================
# 6. Injury risk % (display only — does NOT change PPG)
# ============================================================
depth_hist_raw = nfl.load_depth_charts([2023, 2024, 2025]).to_pandas()
depth_hist = normalize_depth_charts(depth_hist_raw, seasons=[2023, 2024, 2025])
depth_hist = depth_hist[depth_hist["position"].isin(["QB", "RB", "WR", "TE"])]
if "team" in depth_hist.columns:
    depth_hist = depth_within_position(depth_hist)
else:
    depth_hist = depth_hist.assign(
        depth=pd.to_numeric(depth_hist["pos_rank"], errors="coerce")
        .fillna(4)
        .clip(1, 4)
        .astype(int)
    )

starter_seasons = depth_hist[depth_hist["depth"] == 1][["gsis_id", "season"]].drop_duplicates()

games_by_season = (
    df.groupby(["player_id", "season"])
    .size()
    .reset_index(name="games_played")
)

starter_games = games_by_season.merge(
    starter_seasons,
    left_on=["player_id", "season"],
    right_on=["gsis_id", "season"],
    how="inner",
)
starter_games["missed"] = (17 - starter_games["games_played"]).clip(lower=0)

durability = (
    starter_games.groupby("player_id")["missed"]
    .mean()
    .reset_index()
    .rename(columns={"missed": "avg_missed_as_starter"})
)

agg = agg.merge(durability, on="player_id", how="left")
agg["avg_missed_as_starter"] = agg["avg_missed_as_starter"].fillna(0)

# Seasons actually present in our fantasy_points sample (not career years_exp)
seasons_played = (
    df.groupby("player_id")["season"]
    .nunique()
    .rename("seasons_in_sample")
    .reset_index()
)
agg = agg.merge(seasons_played, on="player_id", how="left")
agg["seasons_in_sample"] = agg["seasons_in_sample"].fillna(1).clip(lower=1)

def injury_risk(row):
    """
    0–100 severity score of recent unavailability.
    Based on games played vs expected in the 2023–2025 sample,
    with a small bump for missed games while listed as a starter.
    Not a probability of missing the next game.
    """
    games = float(row.get("games", 0) or 0)
    seasons = float(row.get("seasons_in_sample", 1) or 1)
    exp = float(row.get("years_exp", 0) or 0)

    # Thin history → don't flag
    if exp < 2 or games < 8:
        return 0.0

    expected = 17 * seasons
    missed_pct = max(0.0, 1.0 - (games / expected))

    # Full availability ≈ 0; ~3 misses/year ≈ 18; ~6/year ≈ 35
    risk = min(100.0, missed_pct * 100.0)

    starter_missed = float(row.get("avg_missed_as_starter", 0) or 0)
    risk = min(100.0, risk + starter_missed * 2.0)

    return round(risk, 1)

agg["injury_risk"] = agg.apply(injury_risk, axis=1)

# ============================================================
# 7. VORP (league-calibrated)
# ============================================================
replacement_n = {"QB": 5, "RB": 20, "WR": 22, "TE": 8}
agg["vorp"] = 0.0
for pos, n in replacement_n.items():
    mask = agg["position"] == pos
    if mask.sum() >= n:
        repl = agg.loc[mask, "proj_ppg"].nlargest(n).iloc[-1]
        agg.loc[mask, "vorp"] = agg.loc[mask, "proj_ppg"] - repl

def scarcity_boost(row):
    if row["position"] == "TE" and row["vorp"] > 3:
        return row["vorp"] * 1.15
    if row["position"] == "QB" and row["vorp"] > 4:
        return row["vorp"] * 1.08
    return row["vorp"]

agg["vorp_scarce"] = agg.apply(scarcity_boost, axis=1)

# ============================================================
# 8. Tiers
# ============================================================
def assign_tiers(group):
    group = group.sort_values("vorp_scarce", ascending=False).reset_index(drop=True)
    top = group["vorp_scarce"].iloc[0] if len(group) else 1
    min_gap = max(0.6, abs(top) * 0.08)
    tiers, current = [1], 1
    for i in range(1, len(group)):
        if group.iloc[i - 1]["vorp_scarce"] - group.iloc[i]["vorp_scarce"] >= min_gap:
            current += 1
        tiers.append(current)
    group["tier"] = tiers
    return group

agg = pd.concat(
    [assign_tiers(agg[agg["position"] == pos].copy()) for pos in agg["position"].unique()],
    ignore_index=True,
)
agg = agg.sort_values("vorp_scarce", ascending=False).reset_index(drop=True)
agg["rank"] = agg.index + 1
agg["source"] = "veteran"


# ============================================================
# 9. Rookies
# ============================================================
TEAM_FIX = {
    "NOR": "NO", "NOS": "NO",
    "GNB": "GB", "GBP": "GB",
    "KAN": "KC", "KCC": "KC",
    "NWE": "NE", "NEP": "NE",
    "SFO": "SF",
    "TAM": "TB", "TBB": "TB",
    "SDG": "LAC", "SD": "LAC",
    "STL": "LAR", "RAM": "LAR", "LA": "LAR",
    "OAK": "LV", "RAI": "LV", "LVR": "LV",
    "JAC": "JAX",
    "WSH": "WAS", "WFT": "WAS",
    "CRD": "ARI",
    "RAV": "BAL",
    "HTX": "HOU",
    "OTI": "TEN",
}

def fix_team(t):
    if t is None or (isinstance(t, float) and np.isnan(t)):
        return t
    t = str(t).upper().strip()
    return TEAM_FIX.get(t, t)

draft = nfl.load_draft_picks([2026]).to_pandas()
draft = draft[draft["position"].isin(["QB", "RB", "WR", "TE"])].copy()
draft["depth"] = draft["gsis_id"].map(depth_map).fillna(4).clip(1, 4).astype(int)
draft["team"] = draft["team"].map(fix_team)

def draft_ppg(row):
    rnd = int(row["round"]) if pd.notna(row["round"]) else 7
    pos, depth = row["position"], int(row["depth"])

    if pos == "QB":
        return 0.0 if depth != 1 else {1: 14.0, 2: 11.0, 3: 8.0}.get(rnd, 4.0)

    if pos == "RB":
        if depth == 1 and rnd <= 2:
            return {1: 13.5, 2: 11.0}.get(rnd, 8.0)
        if depth == 1:
            return {1: 10.0, 2: 8.5, 3: 7.0}.get(rnd, 5.0)
        return 6.5 if rnd <= 2 else 3.5

    if pos == "WR":
        if depth == 1 and rnd == 1:
            return 12.0
        if depth == 1 and rnd <= 2:
            return 9.0
        if rnd == 1:
            return 7.5
        if depth <= 2 and rnd <= 3:
            return 6.0
        return 3.5

    if pos == "TE":
        if depth == 1:
            return {1: 9.0, 2: 7.5, 3: 6.0}.get(rnd, 5.0)
        return 5.5 if rnd <= 2 else 2.5

    return 3.0

draft["proj_ppg"] = draft.apply(draft_ppg, axis=1)

name_col = "pfr_player_name" if "pfr_player_name" in draft.columns else "player_name"
rookies = draft.rename(columns={"gsis_id": "player_id", name_col: "full_name"})[
    ["player_id", "full_name", "position", "team", "proj_ppg", "depth"]
].dropna(subset=["player_id"])

# Drop anyone already in the veteran table
rookies = rookies[~rookies["player_id"].isin(agg["player_id"])].copy()

# OL factor (RB only)
rookies["ol_factor"] = rookies["team"].map(map_ol_team).map(ol_map).fillna(1.0)
rookie_rb = rookies["position"] == "RB"
rookies.loc[rookie_rb, "proj_ppg"] *= rookies.loc[rookie_rb, "ol_factor"]

rookies["vorp_scarce"] = rookies["proj_ppg"] - 9.0
rookies["weighted_ppg"] = rookies["proj_ppg"]
rookies["season_proj"] = (rookies["proj_ppg"] * 17).round(1)
rookies["injury_risk"] = 0.0
rookies["rec_share"] = np.nan
rookies["rush_share"] = np.nan
rookies["source"] = "rookie"
rookies["years_exp"] = 0
rookies["games"] = 0
rookies["seasons_in_sample"] = 0
rookies["avg_missed_as_starter"] = 0.0

rookie_tiers = [
    assign_tiers(rookies[rookies["position"] == pos].copy())
    for pos in rookies["position"].unique()
]
rookies = pd.concat(rookie_tiers, ignore_index=True) if rookie_tiers else rookies
agg["team"] = agg["team"].map(fix_team)
# ============================================================
# 10. Final
# ============================================================
combined = pd.concat([agg, rookies], ignore_index=True)
combined = combined.sort_values("vorp_scarce", ascending=False).reset_index(drop=True)
combined["rank"] = combined.index + 1

con.execute("DROP TABLE IF EXISTS draft_rankings")
con.execute("CREATE TABLE draft_rankings AS SELECT * FROM combined")

print(
    combined[
        ["rank", "full_name", "position", "team", "depth",
         "rec_share", "rush_share", "weighted_ppg", "proj_ppg",
         "season_proj", "vorp_scarce", "ol_factor", "injury_risk", "tier", "source"]
    ]
    .head(30)
    .round(2)
    .to_string()
)

print("\nTop rec_share (team target pool):")
print(
    combined[combined["rec_share"].notna()]
    .sort_values("rec_share", ascending=False)[
        ["full_name", "position", "team", "rec_share", "rank"]
    ]
    .head(15)
    .round(3)
    .to_string()
)

print("\nTop rush_share (team carry pool):")
print(
    combined[combined["rush_share"].notna()]
    .sort_values("rush_share", ascending=False)[
        ["full_name", "position", "team", "rush_share", "rank"]
    ]
    .head(15)
    .round(3)
    .to_string()
)

print("\nRB OL penalties (ol_factor < 1.0):")
print(
    combined[(combined["position"] == "RB") & (combined["ol_factor"] < 1.0)][
        ["rank", "full_name", "team", "ol_factor", "proj_ppg", "season_proj"]
    ]
    .sort_values("ol_factor")
    .head(15)
    .round(2)
    .to_string()
)

unmatched = sorted(set(agg["team"].dropna().map(map_ol_team)) - set(ol_map))
if unmatched:
    print("\nTeams with no OL mapping (defaulted to 1.0):", unmatched)