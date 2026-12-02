import sqlite3
from functools import wraps

from flask import (Blueprint, current_app, flash, g, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .models import create_user, get_user_by_email, get_user_by_id

auth = Blueprint('auth', __name__)


@auth.before_app_request
def load_logged_in_user():
    """Runs before every request"""
    user_id = session.get('user_id')
    g.user = get_user_by_id(current_app.config['DATABASE'], user_id) if user_id else None


def login_required(view):
    """Put @login_required under a route to send logged-out visitors to the login page."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash('Please log in first 💕', 'error')
            return redirect(url_for('auth.login'))
        return view(*args, **kwargs)
    return wrapped


@auth.route('/sign-up', methods=['GET', 'POST'])
def sign_up():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm', '')

        if len(username) < 3:
            flash('Username must be at least 3 characters.', 'error')
        elif '@' not in email or '.' not in email:
            flash('Please enter a valid email.', 'error')
        elif len(password) < 8:
            flash('Password must be at least 8 characters.', 'error')
        elif password != confirm:
            flash('Passwords do not match.', 'error')
        else:
            try:
                user_id = create_user(current_app.config['DATABASE'], username, email,
                                      generate_password_hash(password))
            except sqlite3.IntegrityError:
                flash('That username or email is already taken.', 'error')
            else:
                session.clear()
                session['user_id'] = user_id
                flash(f'Welcome, {username}! 🎶', 'success')
                return redirect(url_for('views.homepage'))
    return render_template('sign_up.html')


@auth.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = get_user_by_email(current_app.config['DATABASE'], email)

        if user is None or not check_password_hash(user['password_hash'], password):
            flash('Wrong email or password.', 'error')
        else:
            session.clear()
            session['user_id'] = user['id']
            flash(f"Welcome back, {user['username']}! 🎧", 'success')
            return redirect(url_for('views.homepage'))
    return render_template('login.html')


@auth.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out. Bye for now! 👋', 'success')
    return redirect(url_for('views.homepage'))