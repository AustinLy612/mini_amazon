from decimal import Decimal

from flask_login import UserMixin
from flask import current_app as app
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash

from .. import login


class User(UserMixin):
    def __init__(self, id, email, firstname, lastname):
        self.id = id
        self.email = email
        self.firstname = firstname
        self.lastname = lastname

    @staticmethod
    def get_by_auth(email, password):
        rows = app.db.execute("""
SELECT password, id, email, firstname, lastname
FROM Users
WHERE LOWER(email) = LOWER(:email)
""",
                              email=email.strip())
        if not rows:  # email not found
            return None
        elif not check_password_hash(rows[0][0], password):
            # incorrect password
            return None
        else:
            return User(*(rows[0][1:]))

    @staticmethod
    def email_exists(email, exclude_id=None):
        """Emails are unique case-insensitively; exclude_id skips the user's own row."""
        rows = app.db.execute("""
SELECT email
FROM Users
WHERE LOWER(email) = LOWER(:email) AND (:exclude_id IS NULL OR id <> :exclude_id)
""",
                              email=email.strip(), exclude_id=exclude_id)
        return len(rows) > 0

    @staticmethod
    def register(email, password, firstname, lastname):
        try:
            rows = app.db.execute("""
INSERT INTO Users(email, password, firstname, lastname)
VALUES(:email, :password, :firstname, :lastname)
RETURNING id
""",
                                  email=email.strip().lower(),
                                  password=generate_password_hash(password),
                                  firstname=firstname, lastname=lastname)
            id = rows[0][0]
            return User.get(id)
        except Exception as e:
            # likely email already in use; better error checking and reporting needed;
            # the following simply prints the error to the console:
            print(str(e))
            return None

    @staticmethod
    @login.user_loader
    def get(id):
        rows = app.db.execute("""
SELECT id, email, firstname, lastname
FROM Users
WHERE id = :id
""",
                              id=id)
        return User(*(rows[0])) if rows else None

    @staticmethod
    def profile(id):
        rows = app.db.execute("""
SELECT id, email, firstname, lastname, COALESCE(address, '') AS address, balance
FROM Users
WHERE id = :id
""",
                              id=id)
        if not rows:
            return None
        row = dict(rows[0]._mapping)
        row['balance'] = Decimal(str(row['balance'])).quantize(Decimal('0.01'))
        return row

    @staticmethod
    def update_profile(id, email, firstname, lastname, address):
        """Returns an error message, or None on success. The UNIQUE constraint is the final guard."""
        email = email.strip().lower()
        if User.email_exists(email, exclude_id=id):
            return 'That email address is already used by another account.'
        try:
            app.db.execute("""
UPDATE Users SET email = :email, firstname = :firstname, lastname = :lastname, address = :address
WHERE id = :id
""",
                           id=id, email=email, firstname=firstname.strip(), lastname=lastname.strip(),
                           address=address.strip() or None)
        except IntegrityError:
            return 'That email address is already used by another account.'
        return None

    @staticmethod
    def change_password(id, current_password, new_password):
        rows = app.db.execute('SELECT password FROM Users WHERE id = :id', id=id)
        if not rows or not check_password_hash(rows[0][0], current_password):
            return 'Your current password is incorrect.'
        if check_password_hash(rows[0][0], new_password):
            return 'Choose a new password that differs from your current one.'
        app.db.execute('UPDATE Users SET password = :password WHERE id = :id',
                       id=id, password=generate_password_hash(new_password))
        return None

    @staticmethod
    def adjust_balance(id, amount):
        """Deposit (positive) or withdraw (negative) atomically; never below zero."""
        with app.db.engine.begin() as connection:
            row = connection.execute(text("""
UPDATE Users SET balance = balance + :amount
WHERE id = :id AND balance + :amount >= 0
RETURNING balance
"""), dict(id=id, amount=amount)).first()
        return None if row is None else Decimal(str(row[0])).quantize(Decimal('0.01'))
