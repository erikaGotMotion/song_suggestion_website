import os
from flask import Flask
from .models import init_db

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'this app is going to be great - E&N'
    app.config["DATABASE"] = os.path.join(app.instance_path, "music.db")

    #API KEY
    app.config["LASTFM_API_KEY"] = os.environ.get("LASTFM_API_KEY","f9cb16413429c5dee70a01ec86990c2d")

    os.makedirs(app.instance_path, exist_ok=True)
    init_db(app.config["DATABASE"])

    from .views import views
    from .auth import auth
    
    app.register_blueprint(views,url_prefix='/')
    app.register_blueprint(auth,url_prefix='/')
    return app