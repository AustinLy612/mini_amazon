from flask import Blueprint, flash, redirect, request, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm

from .models.review import Review, ReviewError

bp = Blueprint('reviews', __name__)


def _back(product_id):
    return redirect(url_for('index.product_detail', product_id=product_id) + '#reviews', 303)


@bp.route('/products/<int:product_id>/reviews', methods=['POST'])
@login_required
def save(product_id):
    if not FlaskForm().validate_on_submit():
        flash('The form expired. Reload the page and try again.', 'error')
        return _back(product_id)
    raw = request.form.get('rating', '')
    try:
        rating = int(raw) if raw in ('1', '2', '3', '4', '5') else 0
        outcome = Review.save(current_user.id, product_id, rating, request.form.get('body', ''))
        flash('Thanks! Your review was posted.' if outcome == 'created' else 'Your review was updated.',
              'success')
    except ReviewError as error:
        flash(str(error), 'error')
    return _back(product_id)


@bp.route('/products/<int:product_id>/reviews/delete', methods=['POST'])
@login_required
def delete(product_id):
    if not FlaskForm().validate_on_submit():
        flash('The form expired. Reload the page and try again.', 'error')
    elif Review.delete(current_user.id, product_id):
        flash('Your review was deleted.', 'success')
    else:
        flash('You have no review for this product.', 'error')
    return _back(product_id)
