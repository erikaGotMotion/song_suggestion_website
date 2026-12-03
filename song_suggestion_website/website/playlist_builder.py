import csv
import io
import json
from concurrent.futures import ThreadPoolExecutor

from flask import current_app

from .lastfm import LastFmError, get_top_tracks

MAX_ARTISTS = 20
MAX_PER_ARTIST = 5
MAX_TRACKS = 100


def _fetch(app, artist):
    # Worker threads need their own app context (the Last.fm helpers use current_app)
    with app.app_context():
        try:
            return artist, get_top_tracks(artist), None
        except LastFmError as e:
            return artist, [], str(e)


def build_playlist(artist_names, per_artist=2):
    """
    Turn recommended artists into a playlist.

    Takes each artist's most popular songs 

    Returns (tracks, errors) where tracks = [{"artist": ..., "track": ...}, ...]
    """
    per_artist = max(1, min(per_artist, MAX_PER_ARTIST))
    artists, seen = [], set()
    for name in artist_names:
        name = name.strip()
        if name and name.lower() not in seen:
            seen.add(name.lower())
            artists.append(name)
    artists = artists[:MAX_ARTISTS]

    app = current_app._get_current_object()
    with ThreadPoolExecutor(max_workers=6) as pool:
        fetched = list(pool.map(lambda a: _fetch(app, a), artists))   # map keeps the input order

    errors, by_artist = [], []
    for artist, songs, error in fetched:
        if error:
            errors.append(f'"{artist}": {error}')
        elif not songs:
            errors.append(f'"{artist}": no songs were found.')
        else:
            by_artist.append((artist, songs))

    tracks, used = [], set()
    for _ in range(per_artist):
        for artist, songs in by_artist:
            # next most popular song not already used (also skips duplicate titles)
            available = [s for s in songs if (artist.lower(), s.lower()) not in used]
            if available:
                song = available[0]
                used.add((artist.lower(), song.lower()))
                tracks.append({"artist": artist, "track": song})
    return tracks[:MAX_TRACKS], errors


def clean_tracks(raw_json):
    """Validate a tracks list posted back from a form. Returns a safe list (possibly empty)."""
    try:
        data = json.loads(raw_json or "[]")
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    tracks = []
    for item in data[:MAX_TRACKS]:
        if isinstance(item, dict) and isinstance(item.get("artist"), str) and isinstance(item.get("track"), str):
            artist, track = item["artist"].strip()[:200], item["track"].strip()[:200]
            if artist and track:
                tracks.append({"artist": artist, "track": track})
    return tracks


def tracks_to_csv(tracks):
    """CSV with an 'Artist Name' column, so it can be re-uploaded to the home page as a seed playlist."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Track Name", "Artist Name"])
    for t in tracks:
        writer.writerow([t["track"], t["artist"]])
    return out.getvalue()


def tracks_to_txt(tracks):
    """'Artist - Song' per line: the same format the home page's .txt upload understands."""
    return "\n".join(f'{t["artist"]} - {t["track"]}' for t in tracks) + "\n"