\
import os, json, math, datetime as dt
import pandas as pd

HERE = os.path.dirname(__file__)
DATA = os.path.join(HERE, "data")

# Basic mapping between MLB full team names and abbreviations commonly used on FanGraphs
TEAM_NAME_TO_ABBR = {
    "arizona diamondbacks":"ARI","atlanta braves":"ATL","baltimore orioles":"BAL","boston red sox":"BOS",
    "chicago cubs":"CHC","chicago white sox":"CWS","cincinnati reds":"CIN","cleveland guardians":"CLE",
    "colorado rockies":"COL","detroit tigers":"DET","houston astros":"HOU","kansas city royals":"KC",
    "los angeles angels":"LAA","los angeles dodgers":"LAD","miami marlins":"MIA","milwaukee brewers":"MIL",
    "minnesota twins":"MIN","new york mets":"NYM","new york yankees":"NYY","oakland athletics":"OAK",
    "philadelphia phillies":"PHI","pittsburgh pirates":"PIT","san diego padres":"SD","san francisco giants":"SF",
    "seattle mariners":"SEA","st. louis cardinals":"STL","tampa bay rays":"TB","texas rangers":"TEX",
    "toronto blue jays":"TOR","washington nationals":"WSH"
}
ABBR_TO_TEAM_NAME = {v:k.title() for k,v in TEAM_NAME_TO_ABBR.items()}

def latest_pointer(path):
    p = os.path.join(DATA, path)
    if not os.path.exists(p): 
        return None
    with open(p, "r") as f:
        return json.load(f)

def read_json(path):
    with open(path, "r") as f:
        return json.load(f)

def nearest_hour_index(times, target_iso):
    import datetime as _dt, dateutil.parser as _parser
    # times: list of "YYYY-MM-DDTHH:MM"
    # target_iso: "YYYY-MM-DDTHH:MM:SSZ"
    try:
        t = _parser.isoparse(target_iso)
        if t.tzinfo is None:
            t = t.replace(tzinfo=_dt.timezone.utc)
    except Exception:
        return 0
    best_i, best_diff = 0, None
    for i, s in enumerate(times):
        try:
            tt = _parser.isoparse(s)
            if tt.tzinfo is None:
                tt = tt.replace(tzinfo=_dt.timezone.utc)
        except Exception:
            try:
                tt = _parser.isoparse(s+':00Z')
            except Exception:
                continue
        diff = abs((tt - t).total_seconds())
        if best_diff is None or diff < best_diff:
            best_diff, best_i = diff, i
    return best_i

def main():
    # Team-level features produced by transform.py
    latest_team_manifest = latest_pointer("latest.json")
    if not latest_team_manifest:
        raise SystemExit("No team manifest. Run fetch_fangraphs.py and transform.py first.")
    stamp = latest_team_manifest["date"]
    day_dir = os.path.join(DATA, stamp)
    team_feat_path = os.path.join(day_dir, "features_team.json")
    team_rows = read_json(team_feat_path)
    team_df = pd.DataFrame(team_rows)
    if "team" not in team_df.columns:
        raise SystemExit("features_team.json missing 'team' column")

    # Normalize team column to abbr
    team_df["team_abbr"] = team_df["team"].str.upper()

    # Odds pointer
    odds_ptr = latest_pointer("odds_latest.json")
    odds_df = pd.DataFrame()
    if odds_ptr:
        odds = read_json(os.path.join(HERE, odds_ptr["odds"].lstrip("/")))
        odds_df = pd.DataFrame(odds)
        # map full names -> abbr
        if not odds_df.empty:
            odds_df["home_abbr"] = odds_df["home"].str.lower().map(TEAM_NAME_TO_ABBR)
            odds_df["away_abbr"] = odds_df["away"].str.lower().map(TEAM_NAME_TO_ABBR)

    # Weather pointer
    weather_ptr = latest_pointer("weather_latest.json")
    weather_rows = []
    if weather_ptr:
        weather = read_json(os.path.join(HERE, weather_ptr["weather"].lstrip("/")))
        for g in weather:
            home = g.get("home","")
            away = g.get("away","")
            home_abbr = TEAM_NAME_TO_ABBR.get(str(home).lower())
            away_abbr = TEAM_NAME_TO_ABBR.get(str(away).lower())

            w = g.get("weather") or {}
            hourly = (w.get("hourly") or {})
            times = hourly.get("time") or []
            idx = nearest_hour_index(times, g.get("game_time_utc",""))
            def pick(key):
                arr = hourly.get(key) or []
                try:
                    return arr[idx]
                except Exception:
                    return None
            weather_rows.append({
                "home_abbr": home_abbr,
                "away_abbr": away_abbr,
                "game_time_utc": g.get("game_time_utc"),
                "temp_c": pick("temperature_2m"),
                "wind_speed_mps": pick("wind_speed_10m"),
                "precip_mm": pick("precipitation"),
                "cloudcover_pct": pick("cloudcover"),
                "rh_pct": pick("relative_humidity_2m"),
                "lat": g.get("lat"),
                "lon": g.get("lon"),
                "game_pk": g.get("game_pk"),
            })
    weather_df = pd.DataFrame(weather_rows)

    # Injuries pointer (note: transactions window is baked into the fetch script)
    injuries_ptr = latest_pointer("injuries_latest.json")
    inj_df = pd.DataFrame()
    if injuries_ptr:
        inj = read_json(os.path.join(HERE, injuries_ptr["injuries"].lstrip("/")))
        inj_df = pd.DataFrame(inj)
        if not inj_df.empty:
            # normalize team -> abbr using "team" full name
            inj_df["team_abbr"] = inj_df["team"].astype(str).str.lower().map(TEAM_NAME_TO_ABBR)
            # aggregate simple counts for recent window
            agg = inj_df.groupby("team_abbr").size().rename("injury_events_last_window").reset_index()
            inj_df = agg
        else:
            inj_df = pd.DataFrame(columns=["team_abbr","injury_events_last_window"])

    # Build per-game frame from odds (as the authoritative list of matchups with names)
    if odds_df.empty:
        # Fallback: use weather matchups if odds missing
        base_games = weather_df[["home_abbr","away_abbr","game_time_utc"]].dropna().drop_duplicates()
    else:
        base_games = odds_df[["home_abbr","away_abbr","commence_time","home_ml","away_ml","home_imp","away_imp","total","over_imp","under_imp"]].copy()
        base_games = base_games.rename(columns={"commence_time":"game_time_utc"})

    # Join team features: suffix _home/_away
    # Prepare columns to carry through
    stat_cols = [c for c in team_df.columns if c not in ("team","team_abbr")]
    home_df = team_df.rename(columns={c:f"{c}_home" for c in stat_cols}).rename(columns={"team_abbr":"home_abbr"})
    away_df = team_df.rename(columns={c:f"{c}_away" for c in stat_cols}).rename(columns={"team_abbr":"away_abbr"})

    games = base_games.merge(home_df, on="home_abbr", how="left").merge(away_df, on="away_abbr", how="left")

    # Add injuries per side
    if not inj_df.empty:
        inj_home = inj_df.rename(columns={"team_abbr":"home_abbr","injury_events_last_window":"home_injury_events"})
        inj_away = inj_df.rename(columns={"team_abbr":"away_abbr","injury_events_last_window":"away_injury_events"})
        games = games.merge(inj_home, on="home_abbr", how="left").merge(inj_away, on="away_abbr", how="left")
    else:
        games["home_injury_events"] = None
        games["away_injury_events"] = None

    # Add weather
    if not weather_df.empty:
        games = games.merge(weather_df, on=["home_abbr","away_abbr","game_time_utc"], how="left")

    # Simple modeling helpers
    # Offensive-vs-pitching blend (example)
    if "wrc+_home" in games and "xfip_away" in games:
        games["home_attack_vs_away_pitch"] = games["wrc+_home"] - 10.0*games["xfip_away"]
    if "wrc+_away" in games and "xfip_home" in games:
        games["away_attack_vs_home_pitch"] = games["wrc+_away"] - 10.0*games["xfip_home"]

    # Weather helpers (convert C->F, m/s->mph)
    def c_to_f(x):
        return None if x is None or (isinstance(x,float) and math.isnan(x)) else (x*9/5)+32
    def mps_to_mph(x):
        return None if x is None or (isinstance(x,float) and math.isnan(x)) else x*2.23694

    if "temp_c" in games.columns:
        games["temp_f"] = games["temp_c"].apply(lambda x: None if pd.isna(x) else (x*9/5)+32)
    if "wind_speed_mps" in games.columns:
        games["wind_mph"] = games["wind_speed_mps"].apply(lambda x: None if pd.isna(x) else x*2.23694)

    
    # === Probable Starters (MLB Stats API schedule hydrate) ===
    import requests
    def fetch_schedule_probables(date_iso):
        url = f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&date={date_iso}&hydrate=probablePitcher"
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        sched = r.json()
        rows = []
        for d in sched.get("dates", []):
            for g in d.get("games", []):
                home = g.get("teams",{}).get("home",{}).get("team",{}).get("name")
                away = g.get("teams",{}).get("away",{}).get("team",{}).get("name")
                hp = g.get("teams",{}).get("home",{}).get("probablePitcher",{}).get("fullName")
                ap = g.get("teams",{}).get("away",{}).get("probablePitcher",{}).get("fullName")
                rows.append({"home":home,"away":away,"home_sp":hp,"away_sp":ap})
        return pd.DataFrame(rows)

    prob_df = fetch_schedule_probables(stamp)
    if not prob_df.empty:
        prob_df["home_abbr"] = prob_df["home"].str.lower().map(TEAM_NAME_TO_ABBR)
        prob_df["away_abbr"] = prob_df["away"].str.lower().map(TEAM_NAME_TO_ABBR)

    # === SP ERA- from FanGraphs player table ===
    sp_df = pd.DataFrame()
    sp_path = os.path.join(DATA, stamp, "starting_pitchers_advanced.json")
    if os.path.exists(sp_path):
        sp_df = pd.read_json(sp_path)
        # normalize name column: 'name' or 'player'
        name_col = "name" if "name" in sp_df.columns else ("player" if "player" in sp_df.columns else None)
        if name_col:
            sp_df = sp_df.rename(columns={name_col:"sp_name"})
        # ERA- column might be 'era-' or 'era_minus' depending on CSV; guard
        for c in sp_df.columns:
            if str(c).lower().replace("_","") in ("era-","eraminus","era_minus"):
                sp_df = sp_df.rename(columns={c:"era_minus"})
        sp_df = sp_df[["sp_name","era_minus"]].dropna()
    else:
        sp_df = pd.DataFrame(columns=["sp_name","era_minus"])

    # Map SP ERA- onto probables
    if not prob_df.empty and not sp_df.empty:
        prob_df = prob_df.merge(sp_df.rename(columns={"sp_name":"home_sp"}), on="home_sp", how="left").rename(columns={"era_minus":"home_sp_era_minus"})
        prob_df = prob_df.merge(sp_df.rename(columns={"sp_name":"away_sp"}), on="away_sp", how="left").rename(columns={"era_minus":"away_sp_era_minus"})

    # === Team offense (wRC+, WAR, Off, Def, BsR) ===
    off_path = os.path.join(DATA, stamp, "team_offense.json")
    off_df = pd.DataFrame()
    if os.path.exists(off_path):
        off_df = pd.read_json(off_path)
        # Normalize team column
        tcol = "team" if "team" in off_df.columns else ("name" if "name" in off_df.columns else None)
        if tcol: off_df = off_df.rename(columns={tcol:"team"})
        off_df["team_abbr"] = off_df["team"].str.upper()
        # Standardize likely columns
        cols_map = {}
        for c in list(off_df.columns):
            cl = c.lower()
            if cl == "wrc+": cols_map[c] = "wrc_plus"
            if cl == "war": cols_map[c] = "war"
            if cl in ("off","offense"): cols_map[c] = "off"
            if cl in ("def","defense"): cols_map[c] = "def"
            if cl in ("bsr","baserunning"): cols_map[c] = "bsr"
        off_df = off_df.rename(columns=cols_map)

    # Rolling WAR (per team), using repo history: compute 14-day EMA using committed daily snapshots if present
    # We'll look back up to 30 days of 'team_offense.json' files.
    hist_rows = []
    for d in sorted(os.listdir(os.path.join(DATA)))[-30:]:
        day_file = os.path.join(DATA, d, "team_offense.json")
        if os.path.exists(day_file):
            try:
                df_d = pd.read_json(day_file)
                tcol = "team" if "team" in df_d.columns else ("name" if "name" in df_d.columns else None)
                if not tcol: continue
                df_d["team_abbr"] = df_d[tcol].astype(str).str.upper()
                # war column may be 'WAR' or 'war'
                wcol = "WAR" if "WAR" in df_d.columns else ("war" if "war" in df_d.columns else None)
                if not wcol: continue
                df_d = df_d[["team_abbr", wcol]].rename(columns={wcol:"war"})
                df_d["date"] = d
                hist_rows.append(df_d)
            except Exception:
                pass
    roll_df = pd.DataFrame()
    if hist_rows:
        hist = pd.concat(hist_rows, ignore_index=True)
        # EMA by team
        roll_list = []
        for team, g in hist.groupby("team_abbr"):
            g = g.sort_values("date")
            # simple 14-day EMA of WAR values
            ema = g["war"].ewm(span=14, min_periods=1).mean().iloc[-1]
            roll_list.append({"team_abbr": team, "war_ema14": float(ema)})
        roll_df = pd.DataFrame(roll_list)

    # === Team relief pitching (FIP, xERA) ===
    rel_path = os.path.join(DATA, stamp, "team_relief_pitching.json")
    rel_df = pd.DataFrame()
    if os.path.exists(rel_path):
        rel_df = pd.read_json(rel_path)
        # normalize team column
        tcol = "team" if "team" in rel_df.columns else ("name" if "name" in rel_df.columns else None)
        if tcol: rel_df = rel_df.rename(columns={tcol:"team"})
        rel_df["team_abbr"] = rel_df["team"].str.upper()
        # standardize FIP/xERA naming
        for c in list(rel_df.columns):
            lc = c.lower().replace("-","").replace("_","")
            if lc == "fip": rel_df = rel_df.rename(columns={c:"bullpen_fip"})
            if lc in ("xera","expctedera","expectedera"): rel_df = rel_df.rename(columns={c:"bullpen_xera"})

    # === Pitcher Outs Props (FanDuel) ===
    outs_ptr = latest_pointer("props_outs_latest.json")
    outs_df = pd.DataFrame()
    if outs_ptr:
        outs = read_json(os.path.join(HERE, outs_ptr["props"].lstrip("/")))
        outs_df = pd.DataFrame(outs)
        if not outs_df.empty:
            # We'll pivot to one row per player with O/U line and over/under prices
            pivot = outs_df.pivot_table(index="player", columns="label", values=["line","price"], aggfunc="first")
            pivot.columns = [f"outs_{a}_{b}".lower() for a,b in pivot.columns]
            pivot = pivot.reset_index().rename(columns={"player":"sp_name"})
            outs_df = pivot

    # === Merge all onto games ===
    # Start with games constructed earlier
    games = games.merge(prob_df[["home_abbr","away_abbr","home_sp","away_sp","home_sp_era_minus","away_sp_era_minus"]], on=["home_abbr","away_abbr"], how="left") if not prob_df.empty else games

    # Attach SP pitcher-outs props by name match (string match)
    if not outs_df.empty:
        games = games.merge(outs_df.add_prefix("home_"), left_on="home_sp", right_on="home_sp_name", how="left")
        games = games.drop(columns=[c for c in games.columns if c.endswith("_name")])
        games = games.merge(outs_df.add_prefix("away_"), left_on="away_sp", right_on="away_sp_name", how="left")
        games = games.drop(columns=[c for c in games.columns if c.endswith("_name")])

    # Attach team offense and rolling WAR
    if not off_df.empty:
        off_home = off_df.rename(columns={"team_abbr":"home_abbr","wrc_plus":"home_wrc_plus","war":"home_war","off":"home_off","def":"home_def","bsr":"home_bsr"})
        off_away = off_df.rename(columns={"team_abbr":"away_abbr","wrc_plus":"away_wrc_plus","war":"away_war","off":"away_off","def":"away_def","bsr":"away_bsr"})
        games = games.merge(off_home[["home_abbr","home_wrc_plus","home_war","home_off","home_def","home_bsr"]], on="home_abbr", how="left")
        games = games.merge(off_away[["away_abbr","away_wrc_plus","away_war","away_off","away_def","away_bsr"]], on="away_abbr", how="left")
    if not roll_df.empty:
        games = games.merge(roll_df.rename(columns={"team_abbr":"home_abbr"}), on="home_abbr", how="left")
        games = games.merge(roll_df.rename(columns={"team_abbr":"away_abbr"}).rename(columns={"war_ema14":"war_ema14_away"}), on="away_abbr", how="left")

    # Attach bullpen metrics
    if not rel_df.empty:
        rel_home = rel_df.rename(columns={"team_abbr":"home_abbr"})
        rel_away = rel_df.rename(columns={"team_abbr":"away_abbr"})
        for col in ["bullpen_fip","bullpen_xera"]:
            if col in rel_home.columns:
                games = games.merge(rel_home[["home_abbr", col]].rename(columns={col: f"home_{col}"}), on="home_abbr", how="left")
            if col in rel_away.columns:
                games = games.merge(rel_away[["away_abbr", col]].rename(columns={col: f"away_{col}"}), on="away_abbr", how="left")

    # Output
    out_path = os.path.join(DATA, stamp, "games_features.json")
    games.to_json(out_path, orient="records")
    with open(os.path.join(DATA, "features_games_latest.json"), "w") as f:
        json.dump({"date": stamp, "features": f"/data/{stamp}/games_features.json"}, f, indent=2)

    print("Wrote", out_path, "rows:", len(games))

if __name__ == "__main__":
    main()
