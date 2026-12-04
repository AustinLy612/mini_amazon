from decimal import Decimal

from flask import current_app as app
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


class ReviewError(ValueError):
    pass


class Review:
    @staticmethod
    def for_product(product_id):
        """Newest first, with a verified-purchase flag computed from real orders."""
        rows = app.db.execute('''
SELECT r.id, r.user_id, r.rating, r.body, r.created_at, r.updated_at,
       u.firstname || ' ' || SUBSTR(u.lastname, 1, 1) || '.' AS reviewer,
       EXISTS (SELECT 1 FROM Orders o JOIN OrderItems oi ON oi.order_id = o.id
               WHERE o.buyer_id = r.user_id AND oi.product_id = r.product_id) AS verified
FROM ProductReviews r JOIN Users u ON u.id = r.user_id
WHERE r.product_id = :product_id
ORDER BY r.updated_at DESC, r.id DESC
''', product_id=product_id)
        return [dict(row._mapping, verified=bool(row.verified)) for row in rows]

    @staticmethod
    def summary(product_id):
        rows = app.db.execute('''
SELECT rating, COUNT(*) FROM ProductReviews WHERE product_id = :product_id GROUP BY rating
''', product_id=product_id)
        counts = {star: 0 for star in range(1, 6)}
        for rating, count in rows:
            counts[int(rating)] = count
        total = sum(counts.values())
        average = (Decimal(sum(star * n for star, n in counts.items())) / total).quantize(Decimal('0.1')) \
            if total else Decimal('0.0')
        return dict(count=total, average=average,
                    distribution=[(star, counts[star], round(100 * counts[star] / total) if total else 0)
                                  for star in range(5, 0, -1)])

    @staticmethod
    def get_own(user_id, product_id):
        rows = app.db.execute('''
SELECT id, rating, body, updated_at FROM ProductReviews
WHERE user_id = :user_id AND product_id = :product_id
''', user_id=user_id, product_id=product_id)
        return dict(rows[0]._mapping) if rows else None

    @staticmethod
    def by_user(user_id):
        rows = app.db.execute('''
SELECT r.product_id, p.name, r.rating, r.body, r.updated_at
FROM ProductReviews r JOIN Products p ON p.id = r.product_id
WHERE r.user_id = :user_id
ORDER BY r.updated_at DESC
''', user_id=user_id)
        return [dict(row._mapping) for row in rows]

    @staticmethod
    def save(user_id, product_id, rating, body):
        """Create the user's review, or update it if one exists (one review per product)."""
        if not isinstance(rating, int) or not 1 <= rating <= 5:
            raise ReviewError('Choose a rating from 1 to 5 stars.')
        body = (body or '').strip()
        if not 1 <= len(body) <= 1000:
            raise ReviewError('Write a review of 1 to 1,000 characters.')
        try:
            with app.db.engine.begin() as connection:
                if connection.execute(text('SELECT 1 FROM Products WHERE id = :p'),
                                      dict(p=product_id)).first() is None:
                    raise ReviewError('This product no longer exists.')
                if connection.execute(text('SELECT 1 FROM Inventory WHERE seller_id = :u AND product_id = :p'),
                                      dict(u=user_id, p=product_id)).first():
                    raise ReviewError('Sellers cannot review a product they sell.')
                updated = connection.execute(text('''
UPDATE ProductReviews SET rating = :rating, body = :body, updated_at = CURRENT_TIMESTAMP
WHERE user_id = :user_id AND product_id = :product_id
'''), dict(user_id=user_id, product_id=product_id, rating=rating, body=body)).rowcount
                if not updated:
                    connection.execute(text('''
INSERT INTO ProductReviews(user_id, product_id, rating, body)
VALUES (:user_id, :product_id, :rating, :body)
'''), dict(user_id=user_id, product_id=product_id, rating=rating, body=body))
                return 'updated' if updated else 'created'
        except IntegrityError as error:
            raise ReviewError('Your review could not be saved. Reload the page and try again.') from error

    @staticmethod
    def delete(user_id, product_id):
        return app.db.execute('''
DELETE FROM ProductReviews WHERE user_id = :user_id AND product_id = :product_id
''', user_id=user_id, product_id=product_id) > 0
