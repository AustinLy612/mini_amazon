from flask import Flask
from flask_login import LoginManager
from .config import Config
from .db import DB


login = LoginManager()
login.login_view = 'users.login'


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    app.db = DB(app)
    login.init_app(app)

    from .index import bp as index_bp
    app.register_blueprint(index_bp)

    from .users import bp as user_bp
    app.register_blueprint(user_bp)

    from .carts import bp as carts_bp
    app.register_blueprint(carts_bp)

    from .wishlist import bp as wishlist_bp
    app.register_blueprint(wishlist_bp)

    from .sellers import bp as sellers_bp
    app.register_blueprint(sellers_bp)

    from .milestone3 import bp as milestone3_bp
    app.register_blueprint(milestone3_bp)

    from .account import bp as account_bp
    app.register_blueprint(account_bp)

    from .reviews import bp as reviews_bp
    app.register_blueprint(reviews_bp)

    @app.template_filter('short_date')
    def short_date(value):
        if value is None:
            return ''
        if isinstance(value, str):
            return value[:10]
        return value.strftime('%b %d, %Y')
    
    return app
