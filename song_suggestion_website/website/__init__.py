import os
from dotenv import load_dotenv
from flask import Flask
from .models import init_db

load_dotenv()

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY","dev-only-change-me")
    app.config["DATABASE"] = os.path.join(app.instance_path, "music.db")

    #API KEY
    app.config["LASTFM_API_KEY"] = os.environ.get("LASTFM_API_KEY",'')

    app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024

    os.makedirs(app.instance_path, exist_ok=True)
    init_db(app.config["DATABASE"])

    from .views import views
    from .auth import auth
    
    app.register_blueprint(views,url_prefix='/')
    app.register_blueprint(auth,url_prefix='/')
    return app