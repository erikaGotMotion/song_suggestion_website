import csv
import io
from collections import Counter


class PlaylistError(Exception):
    pass


def _decode(raw):
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise PlaylistError("That file could not be read as text.")


def parse_playlist(file_storage, limit=8):
    """
    Accepts an uploaded .csv or .txt playlist and returns the artists that
    appear most often 

    .csv  -> uses the column whose header contains "artist" (Exportify / Spotify exports)
    .txt  -> one song per line, written "Artist - Song title"
    """
    filename = (file_storage.filename or "").lower()
    if not filename.endswith((".csv", ".txt")):
        raise PlaylistError("Please upload a .csv or .txt playlist file.")

    text = _decode(file_storage.read())
    artists = []

    if filename.endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        column = next((c for c in (reader.fieldnames or []) if "artist" in c.lower()), None)
        if column is None:
            raise PlaylistError("The CSV needs a column with \"Artist\" in its name.")
        for row in reader:
            value = (row.get(column) or "").strip()
            if value:
                artists.append(value.split(";")[0].strip())   # first listed artist on the track
    else:
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            artists.append(line.split(" - ")[0].strip())

    artists = [a for a in artists if a]
    if not artists:
        raise PlaylistError("No artists were found in that file.")

    # Case-insensitive count, but keep a nicely-cased name to display
    counts = Counter(a.lower() for a in artists)
    display = {}
    for a in artists:
        display.setdefault(a.lower(), a)
    return [display[key] for key, _ in counts.most_common(limit)]