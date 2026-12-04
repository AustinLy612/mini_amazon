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

    @staticmethod
    def public_profile(id):
        """Public fields only; email and address are shown by the template only for sellers."""
        rows = app.db.execute("""
SELECT u.id, u.firstname, u.lastname, u.email, COALESCE(u.address, '') AS address,
       EXISTS (SELECT 1 FROM Inventory i WHERE i.seller_id = u.id)
         OR EXISTS (SELECT 1 FROM OrderItems oi WHERE oi.seller_id = u.id) AS is_seller,
       (SELECT COUNT(*) FROM ProductReviews r WHERE r.user_id = u.id) AS review_count
FROM Users u
WHERE u.id = :id
""",
                              id=id)
        if not rows:
            return None
        row = dict(rows[0]._mapping)
        row['is_seller'] = bool(row['is_seller'])
        return row

    @staticmethod
    def seller_summary(id):
        """Listings, sales totals and reviews written by this seller's verified customers."""
        stats = app.db.execute("""
SELECT (SELECT COUNT(*) FROM Inventory WHERE seller_id = :id AND quantity > 0) AS active_listings,
       (SELECT COALESCE(SUM(quantity), 0) FROM OrderItems WHERE seller_id = :id) AS units_sold,
       (SELECT COUNT(DISTINCT order_id) FROM OrderItems WHERE seller_id = :id) AS orders,
       (SELECT COUNT(*) FROM OrderItems WHERE seller_id = :id AND fulfilled_at IS NOT NULL) AS fulfilled_lines,
       (SELECT COUNT(*) FROM OrderItems WHERE seller_id = :id) AS total_lines
""",
                               id=id)[0]
        listings = app.db.execute("""
SELECT p.id, p.name, p.price, p.category, p.image_url, i.quantity
FROM Inventory i JOIN Products p ON p.id = i.product_id
WHERE i.seller_id = :id AND i.quantity > 0 AND p.available
ORDER BY LOWER(p.name), p.id
""",
                                  id=id)
        reviews = app.db.execute("""
SELECT r.rating, r.body, r.updated_at, r.user_id, p.id AS product_id, p.name AS product_name,
       u.firstname || ' ' || SUBSTR(u.lastname, 1, 1) || '.' AS reviewer
FROM ProductReviews r
JOIN Products p ON p.id = r.product_id
JOIN Users u ON u.id = r.user_id
WHERE EXISTS (SELECT 1 FROM Orders o JOIN OrderItems oi ON oi.order_id = o.id
              WHERE o.buyer_id = r.user_id AND oi.product_id = r.product_id AND oi.seller_id = :id)
ORDER BY r.updated_at DESC, r.id DESC
""",
                                 id=id)
        reviews = [dict(row._mapping) for row in reviews]
        average = (Decimal(sum(r['rating'] for r in reviews)) / len(reviews)).quantize(Decimal('0.1')) \
            if reviews else Decimal('0.0')
        stats = dict(stats._mapping)
        return dict(stats=stats, average=average, reviews=reviews,
                    listings=[dict(row._mapping, price=Decimal(str(row.price)).quantize(Decimal('0.01')))
                              for row in listings])
