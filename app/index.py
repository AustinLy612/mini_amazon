from flask import render_template
from flask_login import current_user

from .models.product import Product
from .wishlist import WishlistForm

from flask import Blueprint
bp = Blueprint('index', __name__)


@bp.route('/')
def index():
    # get all available products for sale:
    products = Product.get_all(True)
    # render the page by adding information to the index.html file
    return render_template('index.html',
                           avail_products=products,
                           wishlist_form=WishlistForm())


@bp.route('/products/<int:product_id>')
def product_detail(product_id):
    from flask import abort
    from flask_wtf import FlaskForm
    product = Product.get(product_id)
    if product is None:
        abort(404)
    return render_template('product.html', product=product,
                           offers=Product.offers(product_id), form=FlaskForm())
