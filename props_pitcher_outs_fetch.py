\
"""
Fetch MLB player prop 'pitcher_outs' from The Odds API using the /events/{eventId}/odds endpoint.
We read event IDs from the latest odds pull and then query props for FanDuel.
Env: ODDS_API_KEY must be set.
"""
import os, json, time, requests, datetime as dt
from dateutil.tz import tzutc

HERE = os.path.dirname(__file__)
DATA = os.path.join(HERE, "data")
API_KEY = os.environ.get("ODDS_API_KEY","").strip()

def today():
    return dt.datetime.now(tzutc()).strftime("%Y-%m-%d")

def load_latest_events():
    path = os.path.join(DATA, "odds_events_latest.json")
    if os.path.exists(path):
        with open(path,"r") as f:
            return json.load(f)
    # Build from odds_latest if events weren't saved
    ptr = json.load(open(os.path.join(DATA, "odds_latest.json")))
    events_path = os.path.join(HERE, ptr["odds"].lstrip("/"))
    events = json.load(open(events_path))
    # Odds list might not include id; if so, we need to call sports list. We guard.
    return {"date": ptr["date"], "event_ids": list({e.get("id") for e in events if e.get("id")})}

def fetch_event_props(event_id):
    if not API_KEY:
        raise RuntimeError("ODDS_API_KEY not set")
    url = f"https://api.the-odds-api.com/v4/sports/baseball_mlb/events/{event_id}/odds"
    params = {"markets":"pitcher_outs", "regions":"us,us2", "oddsFormat":"american", "apiKey": API_KEY}
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

def main():
    os.makedirs(DATA, exist_ok=True)
    ids = load_latest_events().get("event_ids", [])
    out_rows = []
    for eid in ids:
        try:
            data = fetch_event_props(eid)
        except Exception:
            continue
        # structure: event data with bookmakers -> markets -> outcomes
        for b in data.get("bookmakers", []):
            if b.get("title") != "FanDuel": continue
            for m in b.get("markets", []):
                if m.get("key") != "pitcher_outs": continue
                for o in m.get("outcomes", []):
                    out_rows.append({
                        "event_id": data.get("id") or eid,
                        "commence_time": data.get("commence_time"),
                        "player": o.get("description") or o.get("name"),
                        "label": o.get("name"),  # Over/Under
                        "line": o.get("point"),
                        "price": o.get("price"),
                    })
        time.sleep(0.15)
    date = today()
    outdir = os.path.join(DATA, date)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "props_pitcher_outs_fanduel.json"), "w") as f:
        json.dump(out_rows, f, indent=2)
    with open(os.path.join(DATA, "props_outs_latest.json"), "w") as f:
        json.dump({"date": date, "props": f"/data/{date}/props_pitcher_outs_fanduel.json"}, f, indent=2)
    print(f"Wrote {len(out_rows)} pitcher-outs rows")

if __name__ == "__main__":
    main()
