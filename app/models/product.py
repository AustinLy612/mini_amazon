from flask import current_app as app


class Product:
    @staticmethod
    def top_k(k):
        rows = app.db.execute('''
SELECT id, name, price FROM Products
ORDER BY price DESC, id ASC LIMIT :k
''', k=k)
        from decimal import Decimal
        return [dict(id=r[0], name=r[1], price=Decimal(str(r[2])).quantize(Decimal('0.01')))
                for r in rows]

    def __init__(self, id, name, price, available):
        self.id = id
        self.name = name
        self.price = price
        self.available = available

    @staticmethod
    def get(id):
        rows = app.db.execute('''
SELECT id, name, price, available
FROM Products
WHERE id = :id
''',
                              id=id)
        return Product(*(rows[0])) if rows else None

    @staticmethod
    def get_all(available=True):
        rows = app.db.execute('''
SELECT id, name, price, available
FROM Products
WHERE available = :available
''',
                              available=available)
        return [Product(*row) for row in rows]

    @staticmethod
    def offers(product_id):
        return app.db.execute('''
SELECT i.seller_id, u.firstname || ' ' || u.lastname AS seller_name, i.quantity
FROM Inventory i JOIN Users u ON u.id=i.seller_id
WHERE i.product_id=:product_id
ORDER BY i.quantity DESC, i.seller_id
''', product_id=product_id)

    @staticmethod
    def offer_options(buyer_id):
        # The seller fields are only used for products with exactly one eligible seller.
        rows = app.db.execute('''
SELECT i.product_id, COUNT(*) AS seller_count, MIN(i.seller_id) AS seller_id,
       MIN(u.firstname || ' ' || u.lastname) AS seller_name
FROM Inventory i JOIN Users u ON u.id = i.seller_id
JOIN Products p ON p.id = i.product_id
WHERE p.available AND i.quantity > 0
  AND i.seller_id IS DISTINCT FROM CAST(:buyer_id AS INTEGER)
GROUP BY i.product_id
''', buyer_id=buyer_id)
        return {row.product_id: row for row in rows}
