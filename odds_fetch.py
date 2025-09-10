\
"""
Fetch MLB moneyline odds and totals from The Odds API (free tier available):
- https://the-odds-api.com/
Filters bookmaker="FanDuel" and computes implied probabilities for each side.
Set environment variable ODDS_API_KEY before running.
"""
import os, json, time, requests, math, datetime as dt
from dateutil.tz import tzutc

HERE = os.path.dirname(__file__)
DATA = os.path.join(HERE, "data")

API_KEY = os.environ.get("ODDS_API_KEY", "").strip()
BASE = "https://api.the-odds-api.com/v4/sports/baseball_mlb/odds"

def today_utc():
    return dt.datetime.now(tzutc()).strftime("%Y-%m-%d")

def implied_prob(american):
    # american is int (e.g., -150 or +135)
    if american is None:
        return None
    try:
        a = int(american)
    except:
        return None
    if a < 0:
        return (-a) / ((-a) + 100.0)
    else:
        return 100.0 / (a + 100.0)

def fetch_odds():
    if not API_KEY:
        raise RuntimeError("Set ODDS_API_KEY environment variable")
    params = {
        "regions": "us,us2",
        "markets": "h2h,totals",
        "oddsFormat": "american",
        "dateFormat": "iso",
        "apiKey": API_KEY,
    }
    r = requests.get(BASE, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

def main():
    os.makedirs(DATA, exist_ok=True)
    date = today_utc()
    outdir = os.path.join(DATA, date)
    os.makedirs(outdir, exist_ok=True)

    data = fetch_odds()
    rows = []
    for event in data:
        home = event.get("home_team")
        away = event.get("away_team")
        commence = event.get("commence_time")
        for b in event.get("bookmakers", []):
            if b.get("title") != "FanDuel":
                continue
            markets = {m["key"]: m for m in b.get("markets", [])}
            h2h = markets.get("h2h")
            totals = markets.get("totals")

            home_ml = away_ml = None
            if h2h and h2h.get("outcomes"):
                for o in h2h["outcomes"]:
                    if o["name"] == home:
                        home_ml = o.get("price")
                    elif o["name"] == away:
                        away_ml = o.get("price")
            total_points = over_price = under_price = None
            if totals and totals.get("outcomes"):
                # pick the first line
                line = totals["outcomes"][0].get("point")
                # Find over/under
                for o in totals["outcomes"]:
                    if o["name"].lower() == "over":
                        over_price = o.get("price")
                    if o["name"].lower() == "under":
                        under_price = o.get("price")
                total_points = line

            rows.append({
                "home": home, "away": away, "commence_time": commence,
                "home_ml": home_ml, "away_ml": away_ml,
                "home_imp": implied_prob(home_ml),
                "away_imp": implied_prob(away_ml),
                "total": total_points,
                "over_price": over_price,
                "under_price": under_price,
                "over_imp": implied_prob(over_price),
                "under_imp": implied_prob(under_price),
            })

    with open(os.path.join(outdir, "odds_fanduel.json"), "w") as f:
        json.dump(rows, f, indent=2)

    with open(os.path.join(DATA, "odds_latest.json"), "w") as f:
        json.dump({"date": date, "odds": f"/data/{date}/odds_fanduel.json"}, f, indent=2)

    print(f"Wrote {len(rows)} odds rows")

if __name__ == "__main__":
    main()


# Save event IDs for later props calls
    event_ids = [e.get("id") for e in data if e.get("id")]
    with open(os.path.join(DATA, "odds_events_latest.json"), "w") as f:
        json.dump({"date": date, "event_ids": event_ids}, f, indent=2)
