"""Public user pages: anyone (including guests) can view a user's public summary."""

from flask import Blueprint, abort, render_template

from .models.review import Review
from .models.user import User

bp = Blueprint('profiles', __name__)


@bp.route('/users/<int:user_id>')
def public_profile(user_id):
    profile = User.public_profile(user_id)
    if profile is None:
        abort(404)
    seller = User.seller_summary(user_id) if profile['is_seller'] else None
    return render_template('profile.html', profile=profile, seller=seller,
                           reviews=Review.by_user(user_id))
