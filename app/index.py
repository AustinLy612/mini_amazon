from decimal import Decimal, InvalidOperation
import re

from flask import Blueprint, abort, render_template, request
from flask_login import current_user
from flask_wtf import FlaskForm

from .models.product import CATEGORIES, PER_PAGE, SORTS, Product
from .models.review import Review
from .wishlist import WishlistForm

bp = Blueprint('index', __name__)

MAX_PRICE = Decimal('1000000')


def _price(name, errors):
    raw = request.args.get(name, '').strip()
    if not raw:
        return None
    try:
        value = Decimal(raw)
        if not value.is_finite() or value < 0 or value > MAX_PRICE or value != value.quantize(Decimal('0.01')):
            raise InvalidOperation
    except InvalidOperation:
        errors.append(f'{"Minimum" if name == "min_price" else "Maximum"} price must be a number '
                      'from 0 to 1,000,000 with at most two decimals.')
        return None
    return value


def storefront_filters():
    """Validate query-string filters; invalid values are reported and ignored, never passed to SQL."""
    errors = []
    q = request.args.get('q', '').strip()
    if len(q) > 100:
        errors.append('Search must contain at most 100 characters.')
        q = q[:100]
    category = request.args.get('category', '')
    if category and category not in CATEGORIES:
        errors.append('Choose a category from the list.')
        category = ''
    min_price, max_price = _price('min_price', errors), _price('max_price', errors)
    if min_price is not None and max_price is not None and min_price > max_price:
        errors.append('Minimum price cannot be greater than maximum price.')
        min_price = max_price = None
    raw_rating = request.args.get('min_rating', '')
    min_rating = int(raw_rating) if raw_rating in ('1', '2', '3', '4') else None
    sort = request.args.get('sort', 'featured')
    if sort not in SORTS:
        sort = 'featured'
    raw_page = request.args.get('page', '1')
    page = int(raw_page) if re.fullmatch(r'[0-9]{1,6}', raw_page) else 1
    return dict(q=q, category=category, min_price=min_price, max_price=max_price,
                in_stock=request.args.get('in_stock') == '1', min_rating=min_rating,
                sort=sort, page=page), errors


@bp.route('/')
def index():
    filters, errors = storefront_filters()
    results = Product.search(**filters, per_page=PER_PAGE)
    active = any([filters['q'], filters['category'], filters['min_price'] is not None,
                  filters['max_price'] is not None, filters['in_stock'], filters['min_rating']])
    return render_template('index.html',
                           results=results, filters=filters, errors=errors, active_filters=active,
                           categories=CATEGORIES, sorts=SORTS,
                           offer_options=Product.offer_options(current_user.get_id()),
                           wishlist_form=WishlistForm())


@bp.route('/products/<int:product_id>')
def product_detail(product_id):
    product = Product.get(product_id)
    if product is None:
        abort(404)
    own_review = Review.get_own(current_user.id, product_id) if current_user.is_authenticated else None
    return render_template('product.html', product=product,
                           offers=Product.offers(product_id), form=FlaskForm(),
                           reviews=Review.for_product(product_id),
                           summary=Review.summary(product_id), own_review=own_review)
