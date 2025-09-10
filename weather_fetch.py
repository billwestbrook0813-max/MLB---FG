\
"""
Gets daily weather forecasts for each scheduled MLB game using:
- MLB Stats API schedule to list today's games and venues
- Open-Meteo weather API for hourly forecast at venue coordinates
No API key required for Open-Meteo.
"""
import os, json, datetime as dt, requests, time
from dateutil.tz import tzutc

HERE = os.path.dirname(__file__)
DATA = os.path.join(HERE, "data")

HEADERS = {"User-Agent": "MLB-Weather-Fetch/1.0 (contact: you@example.com)"}

def today_iso():
    return dt.datetime.now(tzutc()).date().isoformat()

def fetch_schedule(date):
    url = f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&date={date}&language=en"
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()

def fetch_venue(venue_id):
    url = f"https://statsapi.mlb.com/api/v1/venues/{venue_id}"
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()

def open_meteo_forecast(lat, lon, start_iso):
    # forecast of temp, wind, precipitation 8 hours around game time
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,precipitation,cloudcover,wind_speed_10m,relative_humidity_2m",
        "timezone": "UTC",
    }
    r = requests.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=30)
    r.raise_for_status()
    return r.json()

def main():
    os.makedirs(DATA, exist_ok=True)
    date = today_iso()
    outdir = os.path.join(DATA, date)
    os.makedirs(outdir, exist_ok=True)

    sched = fetch_schedule(date)
    games = []
    for d in sched.get("dates", []):
        for g in d.get("games", []):
            game_pk = g.get("gamePk")
            game_time = g.get("gameDate")  # UTC
            venue_id = g.get("venue", {}).get("id")
            home = g.get("teams",{}).get("home",{}).get("team",{}).get("name")
            away = g.get("teams",{}).get("away",{}).get("team",{}).get("name")

            lat = lon = None
            if venue_id:
                try:
                    v = fetch_venue(venue_id)
                    loc = v.get("venues",[{}])[0].get("location",{})
                    lat = loc.get("latitude")
                    lon = loc.get("longitude")
                except Exception:
                    pass

            weather = None
            if lat is not None and lon is not None:
                try:
                    weather = open_meteo_forecast(lat, lon, game_time)
                except Exception:
                    weather = None

            games.append({
                "game_pk": game_pk,
                "date": date,
                "game_time_utc": game_time,
                "home": home, "away": away,
                "venue_id": venue_id, "lat": lat, "lon": lon,
                "weather": weather,
            })
            time.sleep(0.2)

    with open(os.path.join(outdir, "weather.json"), "w") as f:
        json.dump(games, f, indent=2)

    with open(os.path.join(DATA, "weather_latest.json"), "w") as f:
        json.dump({"date": date, "weather": f"/data/{date}/weather.json"}, f, indent=2)

    print(f"Wrote weather for {len(games)} games")

if __name__ == "__main__":
    main()
