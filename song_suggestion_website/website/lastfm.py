import requests
from flask import current_app
from .models import get_cached_artist, save_artist

BASE_URL = "https://ws.audioscrobbler.com/2.0/"

class LastFmError(Exception):
    pass

def _call(method, artist, **extra):
    api_key = current_app.config["LASTFM_API_KEY"]
    params = {
        "method": method,
        "artist": artist,
        "api_key": api_key,
        "format": "json",
        "autocorrect": 1,
    }
    params.update(extra)
    response = requests.get(BASE_URL, params=params, timeout=10)
    response.raise_for_status()
    data = response.json()
    if "error" in data:
        raise LastFmError(data.get("message", "Last.fm error"))
    return data

def fetch_artist_from_lastfm(name):
    info = _call("artist.getinfo", name)["artist"]
    tags_raw = _call("artist.getTopTags", name)["toptags"].get("tag", [])
    similar_raw = _call("artist.getSimilar", name, limit=30)["similarartists"].get("artist", [])

     # Tag weights come back as 0-100; normalise to 0-1
    tags = {t["name"].lower(): int(t["count"]) / 100 for t in tags_raw[:10]}
    similar = [{"name": a["name"], "match": float(a["match"])} for a in similar_raw]
    listeners = int(info.get("stats", {}).get("listeners", 0))
 
    return {"name": info["name"], "tags": tags, "similar": similar, "listeners": listeners}

def get_artist_data(name):
    """Return {'name', 'tags', 'similar', 'listeners'} from cache or Last.fm."""
    db_path = current_app.config["DATABASE"]
    cached = get_cached_artist(db_path, name)
    if cached:
        return cached
    data = fetch_artist_from_lastfm(name)
    save_artist(db_path, name, data)
    return data