\
import os, json, pandas as pd

HERE = os.path.dirname(__file__)
DATA_DIR = os.path.join(HERE, "data")

def latest_date():
    with open(os.path.join(DATA_DIR, "latest.json"), "r") as f:
        return json.load(f)["date"]

def colsubset(df, cols):
    return [c for c in cols if c in df.columns]

def main():
    stamp = latest_date()
    day_dir = os.path.join(DATA_DIR, stamp)

    # Read the JSONs created by fetch step.
    team_bat_path = os.path.join(day_dir, "team_batting.json")
    pit_std_path  = os.path.join(day_dir, "pitching_standard.json")

    team_bat = pd.read_json(team_bat_path)
    pit_std  = pd.read_json(pit_std_path)

    keep_bat = ["team","g","pa","wrc+","bb%","k%","iso","obp","slg"]
    keep_pit = ["team","era","fip","xfip","k/9","bb/9","hr/9","war"]
    team_bat = team_bat[colsubset(team_bat, keep_bat)].copy()
    pit_std  = pit_std[colsubset(pit_std, keep_pit)].copy()

    # Example merge
    merged = pd.merge(team_bat, pit_std, on="team", suffixes=("_bat","_pit"))

    # Simple derived feature example
    if "wrc+" in merged.columns and "xfip" in merged.columns:
        merged["off_def_balance"] = merged["wrc+"] - (merged["xfip"] * 10.0)

    out_path = os.path.join(day_dir, "features_team.json")
    merged.to_json(out_path, orient="records")

    with open(os.path.join(DATA_DIR, "features_latest.json"), "w") as f:
        json.dump({"date": stamp, "features": f"/data/{stamp}/features_team.json"}, f, indent=2)

    print("Wrote features:", out_path)

if __name__ == "__main__":
    main()
