import json
from flask import (Blueprint, Response, abort, current_app, flash, g, jsonify, redirect,
                   render_template, request, url_for)
from .auth import login_required
from .lastfm import LastFmError, get_artist_data
from .models import (add_downvote, add_profile_artists, delete_downvote, delete_playlist,
                     delete_profile_artist, delete_saved_suggestion, get_downvotes, get_playlist,
                     get_playlists, get_profile_artists, get_saved_suggestions, save_playlist,
                     save_suggestion)
from .playlist import PlaylistError, parse_playlist
from .playlist_builder import (MAX_ARTISTS, build_playlist, clean_tracks,
                               tracks_to_csv, tracks_to_txt)
from .recommender import recommend

views = Blueprint('views', __name__)

ARTIST_MAX = 5
SEED_MAX = 10
SHOWN = 12     # suggestions shown on screen
SPARES = 12    # extra suggestions kept ready to swap in when one is downvoted

def split_names(text):
     return [n.strip() for n in text.replace('\n', ',').split(',') if n.strip()]

@views.route('/', methods=['GET', 'POST'])
def homepage():
    db = current_app.config['DATABASE']
    results = []
    errors = []
    suggestions = []
    top_genre = []
    spares = []
    saved_names = set()

    if g.user:
        saved_names = {r['artist_name'] for r in get_saved_suggestions(db, g.user['id'])}

    if request.method == 'POST':
        seeds = []   

        #given artists
        given_artists = split_names(request.form.get('artists', ''))
        if len(given_artists) > ARTIST_MAX:

            errors.append(f'{ARTIST_MAX} could not be properly reached.')
            given_artists = given_artists[:ARTIST_MAX]

        seeds += [(n, 'given_artists') for n in given_artists]

        #Uploaded playlist
        playlist = request.files.get('playlist')
        if playlist and playlist.filename:
            try:
                seeds += [(n, 'playlist') for n in parse_playlist(playlist)]
            
            except PlaylistError as e:
                errors.append(str(e))

        #Saved artists
        if g.user and request.form.get('use_profile'):
            seeds += [(r['artist_name'], 'profile') for r in get_profile_artists(db, g.user['id'])]

        #Duplicate removal
        unique, seen = [], set()
        for name, source in seeds:

            if name.lower() not in seen:
                seen.add(name.lower())
                unique.append((name, source))

        if len(unique) > SEED_MAX:
            errors.append(f'{SEED_MAX} gave back an error.')
            unique = unique[:SEED_MAX]

        if not unique:
            errors.append('PLease list artists or upload a playlist first.')

        #Find artists on Last.fm
        saving = []
        for name, source in unique:
            try:
                data = get_artist_data(name)
            
            except LastFmError as e:
                errors.append(f'"{name}": {e}')
                continue
            
            results.append(data)
            
            if source != 'profile':
                saving.append((data['name'], source))

        if results:
            hidden = {r['artist_name'] for r in get_downvotes(db, g.user['id'])} if g.user else set()
            suggestions, top_genre = recommend(results, limit=SHOWN + SPARES, exclude=saved_names | hidden)
            spares = suggestions[SHOWN:]
            suggestions = suggestions[:SHOWN]

            #Save artists in the user's profile
            if g.user and request.form.get('save_to_profile') and saving:
                add_profile_artists(db, g.user['id'], saving)

    return render_template('home.html', results = results, suggestions = suggestions, top_genre = top_genre, errors=errors, saved_names = saved_names, spares = spares)

@views.route('/save-suggestion', methods = ['POST'])
@login_required
def save_suggestion_route():
    name = request.form.get('artist_name', '').strip()

    if not name:
        return jsonify(ok = False), 400
    
    save_suggestion(current_app.config['DATABASE'], g.user['id'], name)

    return jsonify(ok = True)


@views.route('/profile')
@login_required
def profile():
    db = current_app.config['DATABASE']

    return render_template('profile.html', artists=get_profile_artists(db, g.user['id']), saved=get_saved_suggestions(db, g.user['id']),
                           playlists=get_playlists(db, g.user['id']), hidden=get_downvotes(db, g.user['id']))

@views.route('/profile/artist/<int:artist_id>/delete', methods = ['POST'])
@login_required
def remove_artist(artist_id):
    delete_profile_artist(current_app.config['DATABASE'], g.user['id'], artist_id)
    
    return redirect(url_for('views.profile'))


@views.route('/profile/saved/<int:suggestion_id>/delete', methods = ['POST'])
@login_required
def remove_saved(suggestion_id):
    delete_saved_suggestion(current_app.config['DATABASE'], g.user['id'], suggestion_id)
    return redirect(url_for('views.profile'))

#Playlists
def _download(tracks, fmt, name='song-sprout-playlist'):
    if fmt == 'txt':
        body, mimetype, ext = tracks_to_txt(tracks), 'text/plain', 'txt'
    else:
        body, mimetype, ext = tracks_to_csv(tracks), 'text/csv', 'csv'
    safe = ''.join(c if c.isalnum() or c in '-_' else '-' for c in name.lower()).strip('-') or 'playlist'
    return Response(body, mimetype=mimetype, headers={'Content-Disposition': f'attachment; filename={safe}.{ext}'})


@views.route('/playlist/build', methods=['POST'])
def build_playlist_route():
    names = request.form.getlist('artist')[:MAX_ARTISTS]
    try:
        per_artist = int(request.form.get('per_artist', 2))
    except ValueError:
        per_artist = 2

    if not names:
        flash('Get some suggestions first, then build a playlist from them.', 'error')
        return redirect(url_for('views.homepage'))

    tracks, errors = build_playlist(names, per_artist)
    return render_template('playlist.html', tracks=tracks, errors=errors, artists=names, per_artist=per_artist)


@views.route('/playlist/download', methods=['POST'])
def download_playlist():
    tracks = clean_tracks(request.form.get('tracks_json'))
    if not tracks:
        abort(400)
    return _download(tracks, request.form.get('fmt', 'csv'))


@views.route('/playlist/save', methods=['POST'])
@login_required
def save_playlist_route():
    tracks = clean_tracks(request.form.get('tracks_json'))
    name = request.form.get('name', '').strip()[:80] or 'My Song Sprout playlist'
    if not tracks:
        flash('That playlist was empty, so nothing was saved.', 'error')
        return redirect(url_for('views.homepage'))

    save_playlist(current_app.config['DATABASE'], g.user['id'], name, tracks)
    flash(f'Saved "{name}" to your profile 🎧', 'success')
    return redirect(url_for('views.profile'))


@views.route('/profile/playlist/<int:playlist_id>/download')
@login_required
def download_saved_playlist(playlist_id):
    playlist = get_playlist(current_app.config['DATABASE'], g.user['id'], playlist_id)
    if playlist is None:
        abort(404)
    return _download(playlist['tracks'], request.args.get('fmt', 'csv'), playlist['name'])


@views.route('/profile/playlist/<int:playlist_id>/delete', methods=['POST'])
@login_required
def remove_playlist(playlist_id):
    delete_playlist(current_app.config['DATABASE'], g.user['id'], playlist_id)
    return redirect(url_for('views.profile'))

#Downvoting
def _json_names(raw, cap=30):
    try:
        data = json.loads(raw or '[]')
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    return [n.strip()[:200] for n in data if isinstance(n, str) and n.strip()][:cap]


@views.route('/downvote', methods=['POST'])
@login_required
def downvote_route():
    db = current_app.config['DATABASE']
    name = request.form.get('artist_name', '').strip()
    if not name:
        return jsonify(ok=False), 400

    add_downvote(db, g.user['id'], name)

    #Rebuild the recommendations (artist data is cached, so this is quick) and pick ONE replacement
    results = []
    for seed in _json_names(request.form.get('seeds'), cap=20):
        try:
            results.append(get_artist_data(seed))
        except LastFmError:
            continue

    replacement = None
    if results:
        exclude = set(_json_names(request.form.get('shown'), cap=60))   # already on the page
        exclude |= {r['artist_name'] for r in get_saved_suggestions(db, g.user['id'])}
        exclude |= {r['artist_name'] for r in get_downvotes(db, g.user['id'])}
        picks, _ = recommend(results, limit=1, exclude=exclude)
        replacement = picks[0] if picks else None

    html = render_template('_suggestion_card.html', s=replacement, saved_names=set()) if replacement else None
    return jsonify(ok=True, html=html)


@views.route('/profile/hidden/<int:downvote_id>/delete', methods=['POST'])
@login_required
def remove_downvote(downvote_id):
    delete_downvote(current_app.config['DATABASE'], g.user['id'], downvote_id)
    return redirect(url_for('views.profile'))