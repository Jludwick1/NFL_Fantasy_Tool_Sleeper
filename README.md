Here's a complete, professional `README.md` tailored to your project. Copy it into the root of your repo (replace any existing one or create the file).

```markdown
# NFL Fantasy Draft Tool (Sleeper)

A local Streamlit application that builds a custom, league-calibrated fantasy football draft board. It pulls data from the Sleeper API and nflverse, computes opportunity-adjusted projections and VORP with positional scarcity, and provides a live draft interface with injury overlays and dynamic re-ranking.

Built for half-PPR leagues with custom scoring. Designed for real-time use during drafts.

## Features

- Live draft board with checkboxes to mark players as taken or on your roster
- Dynamic positional scarcity adjustment based on historical league draft patterns
- Injury status overlay from the Sleeper API
- Opportunity shares (target share / rush share), offensive line factors, and historical fantasy points
- League-specific scoring pulled directly from your Sleeper league settings
- Filterable by position and injury status
- Session-state roster tracking with automatic slot assignment

## Tech Stack

- **Streamlit** — interactive draft UI
- **DuckDB** — local analytical database
- **pandas / numpy** — data processing
- **nflreadpy** — nflverse data (rosters, stats, depth charts, snap counts)
- **requests** — Sleeper API
- **openpyxl** — Excel export utilities

## Project Structure

```
.
├── app.py                  # Streamlit draft board (main entry point)
├── rankings.py             # Core ranking model (VORP, scarcity, opportunity, OL)
├── scoring.py              # League-specific fantasy point calculation
├── pull_sleeper.py         # Load league scoring & roster settings from Sleeper
├── pull_nflverse.py        # Load players and weekly stats from nflverse
├── reload_players.py       # Refresh player table
├── ol_proxy.py             # Offensive line proxy metrics from play-by-play
├── matchup.py              # Defense vs position analysis
├── excel.py                # Export rankings to Excel (utility)
├── db.py                   # Schema creation
├── data/                   # Static input files (PFF OL rankings, etc.)
├── projections_2026.csv    # External projections
├── 2025_top150_scoring.xlsx
└── 2026_draft_rankings.xlsx
```

## Setup

### 1. Clone and create a virtual environment

```bash
git clone https://github.com/Jludwick1/NFL_Fantasy_Tool_Sleeper.git
cd NFL_Fantasy_Tool_Sleeper
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install streamlit duckdb pandas numpy nflreadpy requests openpyxl
```

Or create a `requirements.txt` with the above packages and run `pip install -r requirements.txt`.

### 3. Build the local database

The app expects a `fantasy.duckdb` file in the project root. It is not committed (too large). Generate it by running the pipeline scripts in roughly this order:

```bash
python db.py
python pull_sleeper.py          # loads your league scoring settings
python pull_nflverse.py         # players + weekly stats
python reload_players.py
python scoring.py               # computes fantasy points with your league scoring
python ol_proxy.py              # optional OL metrics
python matchup.py               # optional matchup data
python rankings.py              # builds the draft_rankings table
```

You will need a Sleeper league ID. It is currently hard-coded in `pull_sleeper.py`. Update `LEAGUE_ID` if you want to use a different league.

### 4. Run the app

```bash
streamlit run app.py
```

The draft board will open in your browser.

## Data Sources

- **Sleeper API** — league settings, player injury status
- **nflverse** (via `nflreadpy`) — player stats, rosters, depth charts, snap counts, play-by-play
- Local Excel/CSV files for additional rankings and projections

## Notes

- `fantasy.duckdb` is gitignored. Regenerate it with the pipeline scripts above.
- The dynamic scarcity logic is calibrated to historical draft patterns from a 12-team half-PPR league.
- `excel.py` contains a hard-coded local path and is only used for exporting rankings.

## License

Personal project. Feel free to fork and adapt.
```
