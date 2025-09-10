\
import os, io, time, json, datetime as dt, pathlib
import requests
import pandas as pd
import yaml
from dateutil.tz import tzutc

HERE = os.path.dirname(__file__)
DATA_DIR = os.path.join(HERE, "data")
os.makedirs(DATA_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "MLB-Model-Daily-Fetch/1.0 (contact: you@example.com)",
    "Accept": "text/csv, */*;q=0.9",
}

def today_stamp():
    return dt.datetime.now(tzutc()).strftime("%Y-%m-%d")

def safe_name(text):
    return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in text)

def read_local_csv(path: str) -> pd.DataFrame:
    # Handles UTF-8/UTF-16 by letting pandas sniff the encoding
    return pd.read_csv(path)

def fetch_csv(url: str) -> pd.DataFrame:
    if url.startswith("file://"):
        local_path = url.replace("file://", "")
        return read_local_csv(local_path)
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return pd.read_csv(io.BytesIO(r.content))


def current_season():
    # Simple heuristic: use the current year as MLB season.
    # (If you prefer pre-season behavior, make this conditional by date.)
    from dateutil.tz import tzutc
    import datetime as _dt
    return _dt.datetime.now(tzutc()).year

def build_fg_url_from_preset(preset: str, season: int) -> str:
    """
    Returns a FanGraphs CSV=1 export URL for a given preset and season.
    Presets supported:
      - team_offense: team batting wRC+, WAR, Off/Def/BsR (type=8 team view)
      - team_relief_pitching: team reliever table with FIP/xERA (splits leaderboard; groupBy=team)
      - starting_pitchers_advanced: player pitching (starters) with ERA- (type=1 advanced)
    """
    if preset == "team_offense":
        # Team batting (leaders) - team split (",ts") and CSV=1
        return (
            "https://www.fangraphs.com/leaders.aspx"
            f"?pos=all&stats=bat&lg=all&qual=0&type=8&season={season}&month=0"
            f"&season1={season}&ind=0&team=0,ts&rost=0&age=0&filter=&players=0&csv=1"
        )
    if preset == "team_relief_pitching":
        # Splits leaderboard, relievers by team, CSV=1
        return (
            "https://www.fangraphs.com/leaders/splits-leaderboards"
            f"?splitArr=42,43,44&position=P&stats=rel&lg=all&season={season}&season1={season}"
            "&groupBy=team&sort=5,1&csv=1"
        )
    if preset == "starting_pitchers_advanced":
        # Pitching leaders (advanced). Users can filter to Starters on FG;
        # here we fetch all pitchers and you can filter by GS/IP cutoff in transform if desired.
        # If you want strictly starters, you can change 'type' or add a filter param later.
        return (
            "https://www.fangraphs.com/leaders.aspx"
            f"?pos=all&stats=pit&lg=all&qual=0&type=1&season={season}&month=0"
            f"&season1={season}&ind=0&team=0&rost=0&age=0&filter=&players=0&csv=1"
        )
    raise ValueError(f"Unknown preset: {preset}")


def load_config(path="config.yml"):
    with open(os.path.join(HERE, path), "r") as f:
        return yaml.safe_load(f)

def normalize_columns(df: pd.DataFrame):
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df

def main(config_path="config.yml"):
    cfg = load_config(config_path)
    stamp = today_stamp()
    day_dir = os.path.join(DATA_DIR, stamp)
    os.makedirs(day_dir, exist_ok=True)

    manifest = {
        "date": stamp,
        "datasets": [],
        "source": "FanGraphs CSV exports or local demo CSVs",
        "note": "Cached once per day. Be nice to FanGraphs.",
    }

    for ds in cfg.get("datasets", []):
        name = safe_name(ds["name"])
        url = ds.get("url")
        if not url:
            season = current_season()
            preset = ds.get("preset")
            if not preset:
                raise RuntimeError(f"Dataset {name} missing url or preset")
            url = build_fg_url_from_preset(preset, season)
        print(f"Fetching {name} from {url} ...")
        df = fetch_csv(url)

        # Save raw CSV
        csv_path = os.path.join(day_dir, f"{name}.csv")
        df.to_csv(csv_path, index=False)

        # Save normalized JSON
        df = normalize_columns(df.copy())
        json_path = os.path.join(day_dir, f"{name}.json")
        df.to_json(json_path, orient="records")

        manifest["datasets"].append({
            "name": name,
            "csv": f"/data/{stamp}/{name}.csv",
            "json": f"/data/{stamp}/{name}.json",
            "rows": int(df.shape[0]),
            "cols": list(df.columns),
        })

        time.sleep(0.2)  # tiny delay

    latest_path = os.path.join(DATA_DIR, "latest.json")
    with open(latest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    print("Done. Wrote manifest:", latest_path)

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yml", help="Path to config.yml or demo_config.yml")
    args = ap.parse_args()
    main(args.config)
