from flask import Blueprint, render_template, request

views = Blueprint('views', __name__)

ARTIST_MAX = 5

@views.route('/', methods = ['GET', 'POST'])

def homepage():
    results = []
    errors = []

    if request.method == 'POST':
        user_input = request.form.get('artists,' '')
        names = [n.strip() for n in raw.split(',') if n.strip()]

        if not names:
            errors.append('One artist name must be entered.')
        else:
            if len(names) > ARTIST_MAX:
                errors.append(f'The first {ARTIST_MAX} were the only artists used.')
                names = names[:ARTISTS_MAX]
                