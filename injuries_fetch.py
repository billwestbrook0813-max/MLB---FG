\
"""
Pulls MLB Injured List (IL) transactions via MLB Stats API (public).
Notes:
- Uses the public Stats API endpoints documented informally by the community.
- We filter transaction types/descriptions containing common IL keywords.
- For production, consider using an official provider (e.g., Sportradar) if your use requires guaranteed uptime/SLA.
"""
import os, json, datetime as dt, time, requests
from dateutil.tz import tzutc

HERE = os.path.dirname(__file__)
DATA = os.path.join(HERE, "data")

HEADERS = {"User-Agent": "MLB-Injury-Fetch/1.0 (contact: you@example.com)"}

IL_KEYWORDS = [
    "10-day injured list","15-day injured list","60-day injured list",
    "bereavement","concussion","paternity","restricted list","day-to-day",
    "injury","rehab","injured list","transferred to 60-day",
]

def today_utc():
    return dt.datetime.now(tzutc()).strftime("%Y-%m-%d")

def daterange_list(days_back=3, days_forward=0):
    # buffer to catch late postings
    today = dt.date.today()
    dates = []
    for d in range(-days_back, days_forward+1):
        dates.append((today + dt.timedelta(days=d)).strftime("%Y-%m-%d"))
    return dates

def fetch_transactions(date):
    url = f"https://statsapi.mlb.com/api/v1/transactions?date={date}&sportId=1"
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()

def is_injury_txn(txn):
    # Conservative filter based on description and displayText
    desc = (txn.get("description") or "" ).lower()
    disp = (txn.get("displayText") or "" ).lower()
    text = desc + " " + disp
    return any(kw in text for kw in IL_KEYWORDS)

def main():
    os.makedirs(DATA, exist_ok=True)
    outdir = os.path.join(DATA, today_utc())
    os.makedirs(outdir, exist_ok=True)

    all_txns = []
    for d in daterange_list(5, 1):
        try:
            payload = fetch_transactions(d)
        except Exception as e:
            continue
        for tx in payload.get("transactions", []):
            for itm in tx.get("transactions", []):
                if is_injury_txn(itm):
                    # Normalize a few fields
                    all_txns.append({
                        "date": d,
                        "player_id": itm.get("person",{}).get("id"),
                        "player": itm.get("person",{}).get("fullName"),
                        "team_id": itm.get("toTeam",{}).get("id") or itm.get("fromTeam",{}).get("id"),
                        "team": itm.get("toTeam",{}).get("name") or itm.get("fromTeam",{}).get("name"),
                        "type": itm.get("typeDesc"),
                        "text": itm.get("description") or itm.get("displayText"),
                    })
        time.sleep(0.2)

    # Deduplicate by (date, player, text)
    seen = set()
    dedup = []
    for row in all_txns:
        key = (row["date"], row["player"], row["text"])
        if key not in seen:
            seen.add(key)
            dedup.append(row)

    with open(os.path.join(outdir, "injuries.json"), "w") as f:
        json.dump(dedup, f, indent=2)

    # pointer
    with open(os.path.join(DATA, "injuries_latest.json"), "w") as f:
        json.dump({"date": today_utc(), "injuries": f"/data/{today_utc()}/injuries.json"}, f, indent=2)

    print(f"Wrote {len(dedup)} injury rows")

if __name__ == "__main__":
    main()
