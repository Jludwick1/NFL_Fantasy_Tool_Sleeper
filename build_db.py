"""Build fantasy.duckdb from scratch."""
import subprocess
import sys

scripts = [
    "db.py",
    "pull_sleeper.py",
    "pull_nflverse.py",
    "reload_players.py",
    "scoring.py",
    "ol_proxy.py",      # optional but harmless
    "matchup.py",       # optional
    "rankings.py",
]

for script in scripts:
    print(f"\n=== Running {script} ===")
    result = subprocess.run([sys.executable, script], check=False)
    if result.returncode != 0:
        print(f"Failed on {script}")
        sys.exit(result.returncode)

print("\nDatabase build complete. You can now run: streamlit run app.py")