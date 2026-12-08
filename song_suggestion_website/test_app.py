"""
test_app.py - Automated pytest suite covering FR1-FR10 and NFR1-NFR10 for Song Sprout.

Run all tests:
    pytest -v

Run a specific requirement:
    pytest -v -k fr4
"""
import ast
import io
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
from unittest.mock import patch

from website import create_app
from website.lastfm import LastFmError, get_artist_data, get_top_tracks
from website.models import (
    add_downvote,
    get_playlists,
    get_profile_artists,
    get_saved_suggestions,
    get_user_by_email,
    save_playlist,
    save_suggestion,
)
from website.playlist_builder import build_playlist
from website.recommender import recommend

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------- Helpers ----------
def new_app():
    """Create a fresh Flask app backed by an isolated temporary SQLite database."""
    db_path = os.path.join(tempfile.mkdtemp(), "test.db")
    app = create_app()
    app.config.update(
        TESTING=True,
        SECRET_KEY="test-secret",
        DATABASE=db_path,
        LASTFM_API_KEY="fake-api-key",
    )
    from website.models import init_db
    init_db(db_path)
    return app, db_path


def sign_up(client, name="alice", password="password123"):
    """Register a user (which automatically logs them in)."""
    return client.post(
        "/sign-up",
        data={
            "username": name,
            "email": f"{name}@example.com",
            "password": password,
            "confirm": password,
        },
        follow_redirects=True,
    )


def artist(name, similar=(), tags=None):
    """Build a mock Last.fm artist payload."""
    return {
        "name": name,
        "tags": tags or {"indie": 1.0},
        "listeners": 1000,
        "similar": [{"name": n, "match": m} for n, m in similar],
    }


# ---------- Functional Requirements (FR1 - FR10) ----------
def test_fr1_sign_up_log_in_log_out():
    app, _ = new_app()
    browser = app.test_client()

    # Sign up logs the user in
    res = sign_up(browser, "alice", "password123")
    assert b"Welcome, alice" in res.data
    assert browser.get("/profile").status_code == 200

    # Log out clears session
    browser.get("/logout")
    assert browser.get("/profile").status_code == 302

    # Log in with wrong and right credentials
    other = app.test_client()
    bad = other.post("/login", data={"email": "alice@example.com", "password": "wrong"})
    assert b"Wrong email or password" in bad.data

    other.post("/login", data={"email": "alice@example.com", "password": "password123"})
    assert other.get("/profile").status_code == 200


def test_fr2_up_to_five_typed_artists_used():
    app, _ = new_app()
    seen = []
    with patch("website.views.get_artist_data", side_effect=lambda n: seen.append(n) or artist(n)):
        page = app.test_client().post("/", data={"artists": "A, B, C, D, E, F, G"})

    assert seen == ["A", "B", "C", "D", "E"]
    assert b"flash error" in page.data


def test_fr3_csv_and_txt_uploads_work_and_invalid_types_rejected():
    app, _ = new_app()
    uploads = [
        ("p.csv", b"Track,Artist Name\nS1,Queen\nS2,Queen\nS3,Abba\n", ["Queen", "Abba"]),
        ("p.txt", b"Queen - Bohemian Rhapsody\nAbba - Dancing Queen\n", ["Queen", "Abba"]),
        ("p.pdf", b"%PDF-1.4", []),
    ]
    last_page = None
    for filename, content, expected in uploads:
        seen = []
        with patch("website.views.get_artist_data", side_effect=lambda n: seen.append(n) or artist(n)):
            last_page = app.test_client().post(
                "/",
                data={"playlist": (io.BytesIO(content), filename)},
                content_type="multipart/form-data",
            )
        assert seen == expected, filename

    assert b"Please upload a .csv or .txt playlist file." in last_page.data


def test_fr4_suggestions_ranked_with_12_backups_and_exclude_known():
    x = artist("X", [("Alpha", 0.9), ("Beta", 0.5)], tags={"soul": 1.0})
    y = artist("Y", [("Beta", 0.6), ("Gamma", 0.2), ("X", 0.99)], tags={"soul": 0.5})

    suggestions, taste_tags = recommend([x, y])
    assert [s["name"] for s in suggestions] == ["Beta", "Alpha", "Gamma"]  # 1.1 > 0.9 > 0.2; X excluded
    assert taste_tags[0] == "soul"

    # Excluded (saved/hidden) artists do not appear
    filtered, _ = recommend([x, y], exclude=["beta"])
    assert [s["name"] for s in filtered] == ["Alpha", "Gamma"]

    # Web route renders up to 12 visible suggestions + up to 12 backup cards in #spare-cards
    app, db = new_app()
    browser = app.test_client()
    sign_up(browser, "alice")
    save_suggestion(db, 1, "Rec0")
    add_downvote(db, 1, "Rec1")

    many = artist("Seed", [(f"Rec{i}", round(0.99 - i * 0.01, 2)) for i in range(40)])
    with patch("website.views.get_artist_data", return_value=many):
        html = browser.post("/", data={"artists": "Seed"}).data.decode()

    visible_section, spare_section = html.split('<template id="spare-cards">', 1)
    spare_section = spare_section.split("</template>", 1)[0]

    assert visible_section.count('class="card suggestion"') == 12
    assert spare_section.count('class="card suggestion"') == 12
    assert 'data-artist="Rec0"' not in visible_section
    assert 'data-artist="Rec0"' not in spare_section
    assert 'data-artist="Rec1"' not in visible_section
    assert 'data-artist="Rec1"' not in spare_section


def test_fr5_displays_matched_seed_reasons_and_taste_tags():
    app, _ = new_app()
    data = {
        "X": artist("X", [("Beta", 0.5)], tags={"soul": 1.0}),
        "Y": artist("Y", [("Beta", 0.6)], tags={"funk": 0.8}),
    }
    with patch("website.views.get_artist_data", side_effect=lambda n: data[n]):
        html = app.test_client().post("/", data={"artists": "X, Y"}).data.decode()

    assert "Because you like X, Y" in html
    assert '<span class="chip">soul</span>' in html
    assert '<span class="chip">funk</span>' in html


def test_fr6_every_suggestion_has_youtube_listen_link():
    app, _ = new_app()
    with patch("website.views.get_artist_data", return_value=artist("Seed", [("Etta James", 0.9)])):
        html = app.test_client().post("/", data={"artists": "Seed"}).data.decode()

    assert "https://www.youtube.com/results?search_query=Etta%20James" in html


def test_fr7_save_view_and_remove_suggestions_and_profile_artists():
    app, db = new_app()
    browser = app.test_client()
    sign_up(browser, "alice")

    # Save suggestion asynchronously via JSON endpoint (no page reload)
    reply = browser.post("/save-suggestion", data={"artist_name": "Etta James"})
    assert reply.status_code == 200
    assert reply.get_json() == {"ok": True}
    assert b"Etta James" in browser.get("/profile").data

    saved_id = get_saved_suggestions(db, 1)[0]["id"]
    browser.post(f"/profile/saved/{saved_id}/delete")
    assert get_saved_suggestions(db, 1) == []

    # Save input artist to profile, view, and remove
    with patch("website.views.get_artist_data", side_effect=lambda n: artist(n)):
        browser.post("/", data={"artists": "Queen", "save_to_profile": "1"})
    assert [a["artist_name"] for a in get_profile_artists(db, 1)] == ["Queen"]

    artist_id = get_profile_artists(db, 1)[0]["id"]
    browser.post(f"/profile/artist/{artist_id}/delete")
    assert get_profile_artists(db, 1) == []


def test_fr8_saved_profile_artists_reused_as_input():
    app, _ = new_app()
    browser = app.test_client()
    sign_up(browser, "alice")

    with patch("website.views.get_artist_data", side_effect=lambda n: artist(n)):
        browser.post("/", data={"artists": "Queen, Abba", "save_to_profile": "1"})

    seen = []
    with patch("website.views.get_artist_data", side_effect=lambda n: seen.append(n) or artist(n)):
        browser.post("/", data={"use_profile": "1"})

    assert sorted(seen) == ["Abba", "Queen"]


def test_fr9_playlist_builds_1_to_3_popular_songs_per_artist():
    app, _ = new_app()
    with patch("website.playlist_builder.get_top_tracks", return_value=["S1", "S2", "S3", "S4"]):
        with app.app_context():
            for requested, expected_count in [(0, 2), (1, 2), (2, 4), (3, 6)]:
                tracks, errors = build_playlist(["A", "B"], per_artist=requested)
                assert errors == []
                assert len(tracks) == expected_count
            tracks, _ = build_playlist(["A"], per_artist=2)

    assert [t["track"] for t in tracks] == ["S1", "S2"]


def test_fr10_download_save_view_and_delete_playlists():
    app, db = new_app()
    browser = app.test_client()
    tracks_json = json.dumps([{"artist": "Queen", "track": "Bohemian Rhapsody"}])

    # Download as .csv and .txt
    as_csv = browser.post("/playlist/download", data={"tracks_json": tracks_json, "fmt": "csv"})
    as_txt = browser.post("/playlist/download", data={"tracks_json": tracks_json, "fmt": "txt"})
    assert as_csv.data.decode().splitlines() == ["Track Name,Artist Name", "Bohemian Rhapsody,Queen"]
    assert as_txt.data.decode().strip() == "Queen - Bohemian Rhapsody"

    # Save, view on profile, download saved, and delete
    sign_up(browser, "alice")
    browser.post("/playlist/save", data={"name": "Road trip", "tracks_json": tracks_json})
    assert b"Road trip" in browser.get("/profile").data

    playlist_id = get_playlists(db, 1)[0]["id"]
    dl = browser.get(f"/profile/playlist/{playlist_id}/download?fmt=txt")
    assert b"Queen - Bohemian Rhapsody" in dl.data

    browser.post(f"/profile/playlist/{playlist_id}/delete")
    assert get_playlists(db, 1) == []


# ---------- Non-Functional Requirements (NFR1 - NFR10) ----------
def test_nfr1_passwords_stored_as_salted_hashes():
    app, db = new_app()
    sign_up(app.test_client(), "alice", "SuperSecret123")
    sign_up(app.test_client(), "bob", "SuperSecret123")

    hash_a = get_user_by_email(db, "alice@example.com")["pass_hash"]
    hash_b = get_user_by_email(db, "bob@example.com")["pass_hash"]
    assert "SuperSecret123" not in hash_a
    assert hash_a != hash_b  # distinct random salts


def test_nfr2_database_queries_are_parameterized():
    website_dir = os.path.join(HERE, "website")
    for filename in os.listdir(website_dir):
        if filename.endswith(".py"):
            with open(os.path.join(website_dir, filename), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("execute", "executemany"):
                    assert isinstance(node.args[0], ast.Constant), (
                        f"{filename}:{node.lineno} executes non-constant SQL"
                    )

    app, db = new_app()
    bad = app.test_client().post("/login", data={"email": "' OR '1'='1", "password": "x"})
    assert b"Wrong email or password" in bad.data

    sign_up(app.test_client(), "bob'); DROP TABLE users;--")
    assert get_user_by_email(db, "bob'); drop table users;--@example.com") is not None


def test_nfr3_private_pages_require_login_and_isolate_user_data():
    app, db = new_app()
    anon = app.test_client()
    assert anon.get("/profile").status_code == 302
    assert anon.post("/save-suggestion", data={"artist_name": "Queen"}).status_code == 302

    alice, bob = app.test_client(), app.test_client()
    sign_up(alice, "alice")
    sign_up(bob, "bob")

    playlist_id = save_playlist(db, 1, "Alice Secret Mix", [{"artist": "Queen", "track": "S1"}])
    save_suggestion(db, 1, "Alice Secret Artist")

    bob_profile = bob.get("/profile").data
    assert b"Alice Secret Mix" not in bob_profile
    assert b"Alice Secret Artist" not in bob_profile
    assert bob.get(f"/profile/playlist/{playlist_id}/download").status_code == 404

    bob.post(f"/profile/playlist/{playlist_id}/delete")
    assert len(get_playlists(db, 1)) == 1


def test_nfr4_uploads_limited_to_2mb_and_csv_or_txt():
    app, _ = new_app()
    assert app.config["MAX_CONTENT_LENGTH"] == 2 * 1024 * 1024

    oversized = b"Queen - Song\n" * 200_000  # ~2.6 MB
    res = app.test_client().post(
        "/",
        data={"playlist": (io.BytesIO(oversized), "huge.txt")},
        content_type="multipart/form-data",
    )
    assert res.status_code == 413


def test_nfr5_artist_and_track_data_cached_in_database():
    app, _ = new_app()
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(params["method"])
        payloads = {
            "artist.getinfo": {"artist": {"name": "Queen", "stats": {"listeners": "5000"}}},
            "artist.getTopTags": {"toptags": {"tag": [{"name": "rock", "count": 100}]}},
            "artist.getSimilar": {"similarartists": {"artist": [{"name": "Abba", "match": "0.8"}]}},
            "artist.getTopTracks": {"toptracks": {"track": [{"name": "Killer Queen"}]}},
        }
        class Resp:
            ok, status_code = True, 200
            def json(self):
                return payloads[params["method"]]
        return Resp()

    with patch("website.lastfm.requests.get", side_effect=fake_get):
        with app.app_context():
            first_artist = get_artist_data("Queen")
            count_after_first = len(calls)
            second_artist = get_artist_data("Queen")
            assert len(calls) == count_after_first
            assert first_artist == second_artist

            first_tracks = get_top_tracks("Queen")
            count_after_tracks = len(calls)
            second_tracks = get_top_tracks("Queen")
            assert len(calls) == count_after_tracks
            assert first_tracks == second_tracks == ["Killer Queen"]


def test_nfr6_concurrent_track_lookups_and_10s_timeout():
    app, _ = new_app()
    observed_timeouts = []
    active = 0
    max_active = 0
    lock = threading.Lock()

    def slow_top_tracks(name, limit=10):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return [f"{name} Hit"]

    with patch("website.playlist_builder.get_top_tracks", side_effect=slow_top_tracks):
        with app.app_context():
            tracks, errors = build_playlist(["A1", "A2", "A3", "A4"], per_artist=1)

    assert errors == []
    assert len(tracks) == 4
    assert max_active >= 2

    def check_timeout(url, params=None, headers=None, timeout=None):
        observed_timeouts.append(timeout)
        class Resp:
            ok, status_code = True, 200
            def json(self):
                return {"toptracks": {"track": [{"name": "Song"}]}}
        return Resp()

    with patch("website.lastfm.requests.get", side_effect=check_timeout):
        with app.app_context():
            get_top_tracks("TimeoutTestArtist")

    assert observed_timeouts == [10]


def test_nfr7_partial_lastfm_failure_continues_and_shows_error():
    app, _ = new_app()

    def flaky_artist(name):
        if name == "BrokenBand":
            raise LastFmError("Artist not found")
        return artist(name, [("GoodRec", 0.9)], tags={"rock": 1.0})

    with patch("website.views.get_artist_data", side_effect=flaky_artist):
        html = app.test_client().post("/", data={"artists": "BrokenBand, ValidBand"}).data.decode()

    assert "BrokenBand" in html
    assert "Artist not found" in html
    assert "GoodRec" in html


def test_nfr8_responsive_layout_labeled_forms_and_feedback_messages():
    with open(os.path.join(HERE, "website", "templates", "base.html"), encoding="utf-8") as f:
        base_html = f.read()
    with open(os.path.join(HERE, "website", "static", "style.css"), encoding="utf-8") as f:
        css = f.read()

    assert 'name="viewport"' in base_html
    assert "@media" in css
    assert "grid-template-columns: repeat(auto-fill" in css

    for tmpl in ("home.html", "login.html", "sign_up.html"):
        with open(os.path.join(HERE, "website", "templates", tmpl), encoding="utf-8") as f:
            content = f.read()
        for field_id in re.findall(r'<label[^>]+for="([^"]+)"', content):
            assert f'id="{field_id}"' in content, f"Missing input for label {field_id} in {tmpl}"

    app, _ = new_app()
    res = app.test_client().post("/", data={"artists": ""})
    assert b"flash error" in res.data


def test_nfr9_modular_architecture_and_env_config():
    website_dir = os.path.join(HERE, "website")
    expected_modules = {"views.py", "auth.py", "models.py", "lastfm.py", "recommender.py", "playlist_builder.py"}
    assert expected_modules.issubset(set(os.listdir(website_dir)))

    with patch.dict(os.environ, {"SECRET_KEY": "env-secret-val", "LASTFM_API_KEY": "env-lastfm-val"}):
        app = create_app()
        assert app.config["SECRET_KEY"] == "env-secret-val"
        assert app.config["LASTFM_API_KEY"] == "env-lastfm-val"


def test_nfr10_portable_sqlite_setup_and_entrypoints():
    assert os.path.isfile(os.path.join(HERE, "main.py"))
    assert os.path.isfile(os.path.join(HERE, "requirements.txt"))

    with open(os.path.join(HERE, "requirements.txt"), encoding="utf-8") as f:
        reqs = f.read().lower()
    for pkg in ("flask", "requests", "python-dotenv", "pytest"):
        assert pkg in reqs

    app, db_path = new_app()
    assert app.config["DATABASE"].endswith(".db")
    conn = sqlite3.connect(db_path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    conn.close()
    assert {"users", "artist_cache", "track_cache", "playlists", "saved_suggestions"}.issubset(tables)