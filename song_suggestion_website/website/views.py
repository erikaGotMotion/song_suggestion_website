import requests
from flask import Blueprint, render_template, request
from .lastfm import LastFmError, get_artist_data

views = Blueprint('views', __name__)

ARTIST_MAX = 5


@views.route('/', methods=['GET', 'POST'])
def homepage():
    results = []
    errors = []

    if request.method == 'POST':
        user_input = request.form.get('artists', '')
        names = [n.strip() for n in user_input.replace('\n', ',').split(',') if n.strip()]

        if not names:
            errors.append('One artist name must be entered.')
        else:
            if len(names) > ARTIST_MAX:
                errors.append(f'The first {ARTIST_MAX} were the only artists used.')
                names = names[:ARTIST_MAX]

            for name in names:
                try:
                    results.append(get_artist_data(name))
                except LastFmError as e:
                    errors.append(f'"{name}": {e}')
                except requests.exceptions.RequestException:
                    errors.append(f'Last.fm for "{name}" could not be reached, please try again.')

    return render_template('home.html', results=results, errors=errors)