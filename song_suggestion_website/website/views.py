import requests
from flask import Blueprint, render_template, request, current_app, flash, g, jsonify, redirect, render_template, request, url_for 
from .lastfm import LastFmError, get_artist_data
from .models import add_profile_artists, delete_profile_artist, delete_saved_suggestion, get_profile_artists, get_saved_suggestions, save_suggestion 
from .playlist import PlaylistError, parse_playlist
from .recommender import recommend

views = Blueprint('views', __name__)

ARTIST_MAX = 5
SEED_MAX = 10

def split_names(text):
     return [n.strip() for n in text.replace('\n', ',').split(',') if n.strip()]

@views.route('/', methods=['GET', 'POST'])
def homepage():
    db = current_app.config['DATABASE']
    results = []
    errors = []
    suggestions = []
    top_genre = []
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
            suggestions, top_genre = recommend(results)

            #Save artists in the user's profile
            if g.user and request.form.get('save_to_profile') and saving:
                add_profile_artists(db, g.user['id'], saving)

    return render_template('home.html', results = results, suggestions = suggestions, top_genre = top_genre, errors=errors, saved_names = saved_names)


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

    return render_template('profile.html', artists=get_profile_artists(db, g.user['id']), saved=get_saved_suggestions(db, g.user['id']))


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