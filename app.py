import streamlit as st
import duckdb
import requests
import pandas as pd

st.set_page_config(layout="wide", page_title="Draft Board")

con = duckdb.connect("fantasy.duckdb", read_only=True)
df = con.execute("SELECT * FROM draft_rankings ORDER BY rank").df()

# Load latest injuries from Sleeper
players_inj = requests.get("https://api.sleeper.app/v1/players/nfl").json()
injury_map = {}
for pid, p in players_inj.items():
    status = p.get("injury_status") or "Healthy"
    gsis = p.get("gsis_id")
    if gsis:
        injury_map[gsis] = status
df["injury"] = df["player_id"].map(injury_map).fillna("Healthy")

st.title("Draft Board")

# Session state
if "drafted" not in st.session_state:
    st.session_state.drafted = set()
if "my_roster" not in st.session_state:
    st.session_state.my_roster = {}
if "slots" not in st.session_state:
    st.session_state.slots = {
        "QB": None, "RB1": None, "RB2": None,
        "WR1": None, "WR2": None, "TE": None,
        "FLEX1": None, "FLEX2": None,
        "BN1": None, "BN2": None, "BN3": None, "BN4": None
    }

def assign_player(player_id, position):
    slots = st.session_state.slots
    if position == "QB":
        order = ["QB"] + [f"BN{i}" for i in range(1, 5)]
    elif position == "RB":
        order = ["RB1", "RB2", "FLEX1", "FLEX2"] + [f"BN{i}" for i in range(1, 5)]
    elif position == "WR":
        order = ["WR1", "WR2", "FLEX1", "FLEX2"] + [f"BN{i}" for i in range(1, 5)]
    elif position == "TE":
        order = ["TE", "FLEX1", "FLEX2"] + [f"BN{i}" for i in range(1, 5)]
    else:
        order = [f"BN{i}" for i in range(1, 5)]
    for slot in order:
        if slots[slot] is None:
            slots[slot] = player_id
            st.session_state.my_roster[player_id] = slot
            return True
    return False

# ── League-calibrated scarcity (from 2023-2025 draft patterns) ──
LEAGUE_SCARCITY = {
    "QB": {"elite_n": 5,  "cliff_boost": 1.35},  # elite tier then dead zone
    "RB": {"elite_n": 20, "cliff_boost": 1.25},  # 10th RB gone by pick ~22
    "WR": {"elite_n": 22, "cliff_boost": 1.20},
    "TE": {"elite_n": 8,  "cliff_boost": 1.15},  # soft middle
}

def apply_dynamic_scarcity(board, removed_ids):
    """Re-rank remaining players using this league's historical scarcity cliffs."""
    remaining = board[~board["player_id"].isin(removed_ids)].copy()
    remaining["dynamic_vorp"] = remaining["vorp_scarce"].astype(float)

    for pos, cfg in LEAGUE_SCARCITY.items():
        mask = remaining["position"] == pos
        if mask.sum() == 0:
            continue

        pos_players = remaining.loc[mask].sort_values("vorp_scarce", ascending=False)
        n_left = len(pos_players)
        elite_n = cfg["elite_n"]
        boost = cfg["cliff_boost"]

        # Continuous scarcity: starts mild, ramps as supply shrinks toward elite_n
        # supply_ratio < 1 means we're inside/near the scarcity window
        supply_ratio = n_left / max(elite_n, 1)
        if supply_ratio < 2.0:          # start adjusting once under 2× elite depth
            # stronger as supply_ratio approaches 0
            scarcity_factor = 1 + (boost - 1) * max(0, 1.5 - supply_ratio)
            # only boost the top remaining players at the position
            top_n = max(4, min(n_left, elite_n // 2))
            top_idx = pos_players.head(top_n).index
            remaining.loc[top_idx, "dynamic_vorp"] *= scarcity_factor

    remaining = remaining.sort_values("dynamic_vorp", ascending=False).reset_index(drop=True)
    remaining["rank"] = remaining.index + 1
    return remaining

# Controls
dynamic = st.checkbox("Dynamic pos scarcity", value=False)
pos = st.multiselect("Position", ["QB", "RB", "WR", "TE"], default=["QB", "RB", "WR", "TE"])
injury_filter = st.multiselect(
    "Injury Status",
    options=["Healthy", "Questionable", "Doubtful", "Out", "IR"],
    default=["Healthy", "Questionable"]
)
show_taken = st.checkbox("Show taken players", value=False)

removed = st.session_state.drafted | set(st.session_state.my_roster.keys())

df["taken"] = df["player_id"].isin(st.session_state.drafted)
df["mine"] = df["player_id"].isin(st.session_state.my_roster)

view = df[df["position"].isin(pos) & df["injury"].isin(injury_filter)].copy()

if dynamic:
    view = apply_dynamic_scarcity(view, removed if not show_taken else set())
    if not show_taken:
        view = view[~view["player_id"].isin(removed)]
else:
    if not show_taken:
        view = view[~view["player_id"].isin(removed)]
    view = view.sort_values("rank")

left, right = st.columns([4, 1.3])

with left:
    st.subheader("Available Players")
    display_cols = [
        "taken", "mine", "rank", "full_name", "position", "team",
        "injury", "injury_risk", "season_proj", "proj_ppg",
        "rec_share","rush_share", "vorp_scarce", "tier",
    ]
    if dynamic and "dynamic_vorp" in view.columns:
        display_cols.append("dynamic_vorp")
    display_cols.append("player_id")
    display_cols = [c for c in display_cols if c in view.columns]

    edited = st.data_editor(
        view[display_cols],
        column_config={
            "taken": st.column_config.CheckboxColumn("Taken", width="small"),
            "mine": st.column_config.CheckboxColumn("My Pick", width="small"),
            "rank": st.column_config.NumberColumn("Rank", width="small"),
            "full_name": st.column_config.TextColumn("Player"),
            "position": st.column_config.TextColumn("Pos", width="small"),
            "team": st.column_config.TextColumn("Team", width="small"),
            "injury": st.column_config.TextColumn("Status", width="small"),
            "injury_risk": st.column_config.NumberColumn("Risk %", format="%.0f", width="small"),
            "season_proj": st.column_config.NumberColumn("Season", format="%.0f", width="small"),
            "proj_ppg": st.column_config.NumberColumn("PPG", format="%.1f", width="small"),
            "rec_share": st.column_config.NumberColumn("Rec %", format="%.0%", width="small"),
            "rush_share": st.column_config.NumberColumn("Rush %", format="%.0%", width="small"),
            "vorp_scarce": st.column_config.NumberColumn("VORP", format="%.1f", width="small"),
            "tier": st.column_config.NumberColumn("Tier", width="small"),
            "dynamic_vorp": st.column_config.NumberColumn("Dyn VORP", format="%.1f", width="small"),
            "player_id": None,
        },
        disabled=[c for c in display_cols if c not in ("taken", "mine")],
        hide_index=True,
        width="stretch",
        key="board",
    )

    newly_taken = set(edited.loc[edited["taken"], "player_id"])
    if newly_taken - st.session_state.drafted:
        st.session_state.drafted.update(newly_taken)
        st.rerun()

    newly_mine = set(edited.loc[edited["mine"], "player_id"]) - set(st.session_state.my_roster)
    for pid in newly_mine:
        pos_ = df.loc[df["player_id"] == pid, "position"].iloc[0]
        assign_player(pid, pos_)
        st.session_state.drafted.add(pid)
    if newly_mine:
        st.rerun()

with right:
    st.subheader("My Roster")

    def show_slot(label, slot_key):
        pid = st.session_state.slots[slot_key]
        if pid is None:
            st.markdown(f"`{label}`  —")
        else:
            row = df[df["player_id"] == pid].iloc[0]
            st.markdown(f"`{label}`  **{row['full_name']}** · {row['team']}")

    show_slot("QB", "QB")
    show_slot("RB", "RB1")
    show_slot("RB", "RB2")
    show_slot("WR", "WR1")
    show_slot("WR", "WR2")
    show_slot("TE", "TE")
    show_slot("FLEX", "FLEX1")
    show_slot("FLEX", "FLEX2")
    st.divider()
    show_slot("BN", "BN1")
    show_slot("BN", "BN2")
    show_slot("BN", "BN3")
    show_slot("BN", "BN4")

if st.button("Reset All"):
    st.session_state.drafted = set()
    st.session_state.my_roster = {}
    st.session_state.slots = {k: None for k in st.session_state.slots}
    st.rerun()