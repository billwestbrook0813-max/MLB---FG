# MLB FanGraphs Daily Cache (with Tiny API)

This repo fetches **FanGraphs** CSV exports daily, caches them, builds simple features, and serves the latest via a small FastAPI app.

## Quick Start (Demo – no internet needed)

```bash
cd mlb-fg
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Fetch demo data from local sample CSVs
python fetch_fangraphs.py --config demo_config.yml

# Build features
python transform.py

# Run the API
uvicorn app:app --port 8787 --reload
```

Then open:
- http://localhost:8787/latest
- http://localhost:8787/features/latest
- and then fetch the indicated `/data/YYYY-MM-DD/features_team.json` file.

## Switch to Real FanGraphs URLs

1. Open `config.yml` and paste the **CSV=1** export links from FanGraphs (one per dataset).
2. Run:

```bash
python fetch_fangraphs.py --config config.yml
python transform.py
uvicorn app:app --port 8787 --reload
```

## Automate (GitHub Actions)

- Commit this repo to GitHub. The included workflow runs daily at 11:15 UTC, commits the new data to the repo, and keeps `data/latest.json` updated.

## Notes

- Please **respect FanGraphs' terms**. Cache results and keep frequency low (daily is ideal).
- Schemas can change slightly; `transform.py` guards column subsets.
- Extend `transform.py` with your modeling logic (rolling stats, park factors, splits, etc.).


## Injuries, Weather & Odds

### Injuries
- `python injuries_fetch.py` — pulls IL-related transactions from MLB Stats API and writes `injuries.json`.

### Weather (per game)
- `python weather_fetch.py` — uses MLB schedule + venue coords and queries Open-Meteo for hourly forecasts.

### FanDuel Odds & Implied Probability
- Get an API key from The Odds API.
- Set `ODDS_API_KEY` env var, then run `python odds_fetch.py`.
- It filters FanDuel and computes implied probabilities for ML & totals.

### API Endpoints Added
- `/injuries/latest`, `/weather/latest`, `/odds/latest`


## Modeling fields now included
- **SP ERA-** via FanGraphs `starting_pitchers_advanced` table (you paste a CSV=1 link filtered to Starters).
- **Pitcher Outs O/U** via The Odds API (`pitcher_outs` market) — FanDuel filtered.
- **Team offense wRC+, WAR, Off, Def, BsR** via `team_offense` table.
- **Running WAR** — 14-day EMA computed from your repo's daily snapshots.
- **Bullpen FIP/xERA** via `team_relief_pitching` (team relievers table).


## Zero-Click FanGraphs (no manual export)
Use `auto_config.yml` and the fetcher will construct FanGraphs CSV URLs for the current season on its own:

```bash
python fetch_fangraphs.py --config auto_config.yml
```

You can still override any dataset with an explicit `url:` in `config.yml` if you want a different filter.
