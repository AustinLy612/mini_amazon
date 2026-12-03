"""Signed-in user profile: details, password, and account balance."""

from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from wtforms import DecimalField, PasswordField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, InputRequired, Length, NumberRange, Optional, ValidationError

from .models.review import Review
from .models.user import User

bp = Blueprint('account', __name__)


class ProfileForm(FlaskForm):
    firstname = StringField('First name', validators=[DataRequired(), Length(max=255)])
    lastname = StringField('Last name', validators=[DataRequired(), Length(max=255)])
    email = StringField('Email', validators=[DataRequired(), Email(), Length(max=254)])
    address = TextAreaField('Address', validators=[Optional(), Length(max=500)])
    submit = SubmitField('Save changes')

    def validate_email(self, field):
        if User.email_exists(field.data, exclude_id=current_user.id):
            raise ValidationError('That email address is already used by another account.')


class PasswordForm(FlaskForm):
    current_password = PasswordField('Current password', validators=[DataRequired()])
    new_password = PasswordField('New password', validators=[DataRequired(), Length(min=8, max=128, message='Password must be 8 to 128 characters long.')])
    confirm = PasswordField('Confirm new password',
                            validators=[DataRequired(), EqualTo('new_password', message='Passwords must match.')])
    submit = SubmitField('Change password')


class BalanceForm(FlaskForm):
    amount = DecimalField('Amount ($)', places=2,
                          validators=[InputRequired(), NumberRange(min=Decimal('0.01'), max=Decimal('10000'))])
    deposit = SubmitField('Add funds')
    withdraw = SubmitField('Withdraw')

    def validate_amount(self, field):
        if field.data is not None and field.data != field.data.quantize(Decimal('0.01')):
            raise ValidationError('Use at most two decimal places.')


def _page(profile_form=None, password_form=None, balance_form=None, status=200):
    profile = User.profile(current_user.id)
    if profile_form is None:
        profile_form = ProfileForm(prefix='profile', data=dict(
            firstname=profile['firstname'], lastname=profile['lastname'],
            email=profile['email'], address=profile['address']))
    return render_template('account.html', profile=profile,
                           profile_form=profile_form,
                           password_form=password_form or PasswordForm(prefix='password'),
                           balance_form=balance_form or BalanceForm(prefix='balance'),
                           reviews=Review.by_user(current_user.id)), status


@bp.route('/account')
@login_required
def account():
    return _page()


@bp.route('/account/profile', methods=['POST'])
@login_required
def update_profile():
    form = ProfileForm(prefix='profile')
    if not form.validate_on_submit():
        return _page(profile_form=form, status=422)
    error = User.update_profile(current_user.id, form.email.data, form.firstname.data,
                                form.lastname.data, form.address.data or '')
    if error:
        form.email.errors.append(error)
        return _page(profile_form=form, status=409)
    flash('Your profile was updated.', 'success')
    return redirect(url_for('account.account'), 303)


@bp.route('/account/password', methods=['POST'])
@login_required
def change_password():
    form = PasswordForm(prefix='password')
    if not form.validate_on_submit():
        return _page(password_form=form, status=422)
    error = User.change_password(current_user.id, form.current_password.data, form.new_password.data)
    if error:
        form.current_password.errors.append(error)
        return _page(password_form=form, status=400)
    flash('Your password was changed. Use the new password next time you log in.', 'success')
    return redirect(url_for('account.account'), 303)


@bp.route('/account/balance', methods=['POST'])
@login_required
def balance():
    form = BalanceForm(prefix='balance')
    if not form.validate_on_submit():
        return _page(balance_form=form, status=422)
    amount = form.amount.data if form.deposit.data else -form.amount.data
    new_balance = User.adjust_balance(current_user.id, amount)
    if new_balance is None:
        form.amount.errors.append('You cannot withdraw more than your current balance.')
        return _page(balance_form=form, status=400)
    flash(f'{"Added" if amount > 0 else "Withdrew"} ${abs(amount):.2f}. '
          f'Your balance is now ${new_balance:.2f}.', 'success')
    return redirect(url_for('account.account'), 303)


@bp.after_request
def private_account_cache(response):
    response.headers['Cache-Control'] = 'no-store'
    return response
