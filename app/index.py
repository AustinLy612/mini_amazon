from flask import Blueprint, abort, render_template
from flask_login import current_user
from flask_wtf import FlaskForm

from .models.product import Product
from .wishlist import WishlistForm

bp = Blueprint('index', __name__)


@bp.route('/')
def index():
    return render_template('index.html',
                           avail_products=Product.get_all(True),
                           offer_options=Product.offer_options(current_user.get_id()),
                           wishlist_form=WishlistForm())


@bp.route('/products/<int:product_id>')
def product_detail(product_id):
    product = Product.get(product_id)
    if product is None:
        abort(404)
    return render_template('product.html', product=product,
                           offers=Product.offers(product_id), form=FlaskForm())
