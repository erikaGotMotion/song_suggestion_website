SONG SPROUT - A website that suggests artists and songs based on user preferences.

Overview:
Song Sprout is a Flask web application that recommends new music artists using
Last.fm similarity scores and tag data, lets users build playlists from the
top tracks of suggested artists (1 to 3 songs per artist), and provides user
accounts to save artists, suggestions, hidden artists, and playlists in a
portable SQLite database.

Project Structure
-----------------
- main.py                  : Application entry point
- requirements.txt           : Python dependencies
- test_app.py              : Automated pytest suite for requirements
- .env                     : Environment variables (LASTFM_API_KEY, SECRET_KEY)
- instance/music.db        : SQLite database (auto-created on startup)
- website/
  - __init__.py            : Flask app factory and configuration
  - views.py               : Homepage, recommendations, playlists, profile, downvote routes
  - auth.py                : Sign up, log in, log out, and login_required decorator
  - models.py              : SQLite schema, caching, and CRUD queries
  - lastfm.py              : Last.fm API client (with caching and 10s timeout)
  - recommender.py         : Similarity scoring, exclusions, and top taste tags
  - playlist.py            : .csv and .txt uploaded playlist parser
  - playlist_builder.py    : Concurrent top-track playlist builder and exporters
  - templates/             : HTML/Jinja2 templates
  - static/style.css       : Responsive styles

  Installation
------------
1. Open a terminal in the project directory containing main.py and
   requirements.txt:
     cd song_suggestion_website/song_suggestion_website

2. (Recommended) Create and activate a virtual environment:
     # macOS / Linux
     python3 -m venv .venv
     source .venv/bin/activate

     # Windows (Command Prompt)
     python -m venv .venv
     .venv\Scripts\activate

     # Windows (PowerShell)
     python -m venv .venv
     .venv\Scripts\Activate.ps1

3. Install dependencies:
     pip install -r requirements.txt

4. Configure environment variables:
   Create or update a .env file in the project root (next to main.py) with:
     LASTFM_API_KEY=your_lastfm_api_key_here
     SECRET_KEY=your_random_secret_key_here

Running the Application
-----------------------
Start the development server from the project directory (next to main.py):
  python main.py

Then open your browser to:
  http://127.0.0.1:5000

Running the Test Suite (test_app.py)
------------------------------------
The tests in test_app.py use temporary SQLite databases and mock Last.fm
responses so they do not modify your real database or require network access.

1. Run all tests:
     pytest -v

2. Run tests for a specific requirement (for example, FR4 or FR9):
     pytest -v -k fr4
     pytest -v -k fr9

3. Run only functional or non-functional tests by name pattern:
     pytest -v -k test_fr
     pytest -v -k test_nfr
