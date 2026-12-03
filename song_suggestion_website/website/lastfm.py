import requests
from flask import current_app
from .models import get_cached_artist, get_cached_tracks, save_artist, save_tracks

BASE_URL = "https://ws.audioscrobbler.com/2.0/"
HEADERS = {"User-Agent": "SongSprout/1.0 (class project)"}

class LastFmError(Exception):
    pass


def _call(method, artist, **extra):
    api_key = current_app.config["LASTFM_API_KEY"]
    if not api_key:
        raise LastFmError("no Last.fm API key is set (see the .env file).")

    params = {
        "method": method,
        "artist": artist,
        "api_key": api_key,
        "format": "json",
        "autocorrect": 1,
    }
    params.update(extra)

    try:
        response = requests.get(BASE_URL, params=params, headers=HEADERS, timeout=10)
    except requests.exceptions.RequestException as exc:
        current_app.logger.error("Last.fm request failed: %s", type(exc).__name__)
        raise LastFmError(f"could not connect to Last.fm ({type(exc).__name__}).") from exc

    # Read Last.fm'serror before checking status
    try:
        data = response.json()
    except ValueError:
        raise LastFmError(f"Last.fm sent a reply that could not be read (HTTP {response.status_code}).")

    if "error" in data:
        raise LastFmError(data.get("message", "Last.fm error"))
    if not response.ok:
        raise LastFmError(f"Last.fm returned HTTP {response.status_code}.")
    return data


def fetch_artist_from_lastfm(name):
    info = _call("artist.getinfo", name).get("artist", {})
    tags_raw = _call("artist.getTopTags", name).get("toptags", {}).get("tag", [])
    similar_raw = _call("artist.getSimilar", name, limit=30).get("similarartists", {}).get("artist", [])

    # Tag weights come back as 0-100 normalise to 0-1
    tags = {t["name"].lower(): int(t["count"]) / 100 for t in tags_raw[:10]}
    similar = [{"name": a["name"], "match": float(a["match"])} for a in similar_raw]
    listeners = int(info.get("stats", {}).get("listeners", 0))

    return {"name": info.get("name", name), "tags": tags, "similar": similar, "listeners": listeners}


def get_artist_data(name):
    """Return {'name', 'tags', 'similar', 'listeners'} from cache or Last.fm."""
    db_path = current_app.config["DATABASE"]
    cached = get_cached_artist(db_path, name)
    if cached:
        return cached
    data = fetch_artist_from_lastfm(name)
    save_artist(db_path, name, data)
    return data

def get_top_tracks(name, limit=10):
    """Return an artist's most popular song titles (most popular first)"""
    db_path = current_app.config["DATABASE"]
    cached = get_cached_tracks(db_path, name)
    if cached is not None:
        return cached

    raw = _call("artist.getTopTracks", name, limit=limit).get("toptracks", {}).get("track", [])
    if isinstance(raw, dict):      # Last.fm returns a single dict when there is only one track
        raw = [raw]
    tracks = [t["name"] for t in raw if t.get("name")]
    if tracks:                     # don't cache empty answers
        save_tracks(db_path, name, tracks)
    return tracks