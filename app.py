\
import os, json
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

HERE = os.path.dirname(__file__)
DATA = os.path.join(HERE, "data")

app = FastAPI(title="MLB FanGraphs Cache")

@app.get("/latest")
def latest_manifest():
    path = os.path.join(DATA, "latest.json")
    if not os.path.exists(path):
        raise HTTPException(404, "No data yet")
    with open(path, "r") as f:
        return json.load(f)

@app.get("/features/latest")
def features_pointer():
    path = os.path.join(DATA, "features_latest.json")
    if not os.path.exists(path):
        raise HTTPException(404, "No features yet")
    with open(path, "r") as f:
        return json.load(f)

@app.get("/data/{date}/{filename}")
def serve_file(date: str, filename: str):
    path = os.path.join(DATA, date, filename)
    if not os.path.exists(path):
        raise HTTPException(404, "File not found")
    return FileResponse(path)
\

@app.get("/injuries/latest")
def injuries_latest():
    path = os.path.join(DATA, "injuries_latest.json")
    if not os.path.exists(path):
        raise HTTPException(404, "No injuries yet")
    with open(path, "r") as f:
        return json.load(f)

@app.get("/weather/latest")
def weather_latest():
    path = os.path.join(DATA, "weather_latest.json")
    if not os.path.exists(path):
        raise HTTPException(404, "No weather yet")
    with open(path, "r") as f:
        return json.load(f)

@app.get("/odds/latest")
def odds_latest():
    path = os.path.join(DATA, "odds_latest.json")
    if not os.path.exists(path):
        raise HTTPException(404, "No odds yet")
    with open(path, "r") as f:
        return json.load(f)


@app.get("/features/games/latest")
def features_games_pointer():
    path = os.path.join(DATA, "features_games_latest.json")
    if not os.path.exists(path):
        raise HTTPException(404, "No per-game features yet")
    with open(path, "r") as f:
        return json.load(f)


@app.get("/props/outs/latest")
def props_outs_latest():
    path = os.path.join(DATA, "props_outs_latest.json")
    if not os.path.exists(path):
        raise HTTPException(404, "No pitcher-outs props yet")
    with open(path, "r") as f:
        return json.load(f)
