from decimal import Decimal

from flask import current_app as app
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


CATEGORIES = ['Books & Stationery', 'Clothing', 'Electronics', 'Grocery', 'Home & Kitchen',
              'Office', 'Outdoors', 'Toys & Games', 'General']

# Whitelisted ORDER BY clauses: user input only ever selects a key, never SQL text.
SORTS = {
    'featured': ('Most reviewed', 'review_count DESC, avg_rating DESC, id ASC'),
    'price_asc': ('Price: low to high', 'price ASC, id ASC'),
    'price_desc': ('Price: high to low', 'price DESC, id ASC'),
    'rating': ('Highest rated', 'avg_rating DESC, review_count DESC, id ASC'),
    'name': ('Name: A to Z', 'LOWER(name) ASC, id ASC'),
    'newest': ('Newest arrivals', 'id DESC'),
}

PER_PAGE = 9

_CATALOG = '''
SELECT p.id, p.name, p.price, p.category, p.description, p.image_url,
       COALESCE(r.avg_rating, 0) AS avg_rating,
       COALESCE(r.review_count, 0) AS review_count,
       COALESCE(s.stock, 0) AS stock,
       COALESCE(s.seller_count, 0) AS seller_count
FROM Products p
LEFT JOIN (SELECT product_id, AVG(rating * 1.0) AS avg_rating, COUNT(*) AS review_count
           FROM ProductReviews GROUP BY product_id) r ON r.product_id = p.id
LEFT JOIN (SELECT product_id, SUM(quantity) AS stock,
                  SUM(CASE WHEN quantity > 0 THEN 1 ELSE 0 END) AS seller_count
           FROM Inventory GROUP BY product_id) s ON s.product_id = p.id
WHERE p.available
'''


class ProductError(ValueError):
    pass


def like_pattern(term):
    """Escape LIKE wildcards so user text is matched literally."""
    escaped = term.lower().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return '%' + escaped + '%'


def category_slug(category):
    """'Home & Kitchen' -> 'home-kitchen'; names the static category illustration."""
    slug = ''.join(ch if ch.isalnum() else '-' for ch in (category or 'General').lower())
    return '-'.join(part for part in slug.split('-') if part) or 'general'


def _rating(value):
    return Decimal(str(value or 0)).quantize(Decimal('0.1'))


class Product:
    @staticmethod
    def top_k(k):
        rows = app.db.execute('''
SELECT id, name, price FROM Products
ORDER BY price DESC, id ASC LIMIT :k
''', k=k)
        return [dict(id=r[0], name=r[1], price=Decimal(str(r[2])).quantize(Decimal('0.01')))
                for r in rows]

    def __init__(self, id, name, price, available, category='General', description='',
                 image_url=None, creator_id=None, creator=None):
        self.id = id
        self.name = name
        self.price = price
        self.available = available
        self.category = category
        self.description = description
        self.image_url = image_url
        self.creator_id = creator_id
        self.creator = creator

    @staticmethod
    def get(id):
        rows = app.db.execute('''
SELECT p.id, p.name, p.price, p.available, p.category, p.description, p.image_url, p.creator_id,
       u.firstname || ' ' || u.lastname AS creator
FROM Products p LEFT JOIN Users u ON u.id = p.creator_id
WHERE p.id = :id
''',
                              id=id)
        return Product(*(rows[0])) if rows else None

    @staticmethod
    def get_all(available=True):
        rows = app.db.execute('''
SELECT id, name, price, available, category, description, image_url, creator_id
FROM Products
WHERE available = :available
''',
                              available=available)
        return [Product(*row) for row in rows]

    @staticmethod
    def categories():
        rows = app.db.execute('SELECT DISTINCT category FROM Products WHERE available ORDER BY category')
        return [row[0] for row in rows]

    @staticmethod
    def search(q='', category='', min_price=None, max_price=None, in_stock=False,
               min_rating=None, sort='featured', page=1, per_page=PER_PAGE):
        """Keyword search, filters, ranking and pagination in one parameterized query."""
        conditions, params = [], {}
        if q:
            conditions.append("(LOWER(name) LIKE :pattern ESCAPE '\\' "
                              "OR LOWER(description) LIKE :pattern ESCAPE '\\' "
                              "OR LOWER(category) LIKE :pattern ESCAPE '\\')")
            params['pattern'] = like_pattern(q)
        if category:
            conditions.append('category = :category')
            params['category'] = category
        if min_price is not None:
            conditions.append('price >= :min_price')
            params['min_price'] = min_price
        if max_price is not None:
            conditions.append('price <= :max_price')
            params['max_price'] = max_price
        if in_stock:
            conditions.append('stock > 0')
        if min_rating:
            conditions.append('avg_rating >= :min_rating')
            params['min_rating'] = min_rating
        where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
        scope = '(' + _CATALOG + ') catalog' + where
        order = SORTS.get(sort, SORTS['featured'])[1]
        with app.db.engine.connect() as connection:
            total = connection.execute(text('SELECT COUNT(*) FROM ' + scope), params).scalar_one()
            pages = max(1, -(-total // per_page))
            page = min(max(1, page), pages)
            params.update(limit=per_page, offset=(page - 1) * per_page)
            rows = connection.execute(text('SELECT * FROM ' + scope + ' ORDER BY ' + order
                                           + ' LIMIT :limit OFFSET :offset'), params).mappings().all()
        items = [dict(row, price=Decimal(str(row['price'])).quantize(Decimal('0.01')),
                      avg_rating=_rating(row['avg_rating'])) for row in rows]
        return dict(items=items, total=total, page=page, pages=pages, per_page=per_page,
                    first=(page - 1) * per_page + 1 if total else 0,
                    last=(page - 1) * per_page + len(items))

    @staticmethod
    def _name_taken(connection, name, exclude_id=None):
        return connection.execute(text('''
SELECT id FROM Products WHERE LOWER(name) = LOWER(:name) AND id IS DISTINCT FROM CAST(:exclude AS INTEGER)
'''), dict(name=name, exclude=exclude_id)).first()

    @staticmethod
    def create(seller_id, name, category, description, price, quantity, image_url=None):
        """A seller creates a catalog product and its first listing atomically."""
        name = ' '.join(name.split())
        try:
            with app.db.engine.begin() as connection:
                existing = Product._name_taken(connection, name)
                if existing:
                    raise ProductError(f'A product named "{name}" already exists (Product #{existing[0]}). '
                                       'Add a listing for it from the catalog instead.')
                product_id = connection.execute(text('''
INSERT INTO Products(name, price, available, category, description, image_url, creator_id)
VALUES (:name, :price, TRUE, :category, :description, :image_url, :seller_id) RETURNING id
'''), dict(name=name, price=price, category=category, description=description,
           image_url=image_url or None, seller_id=seller_id)).scalar_one()
                connection.execute(text('''
INSERT INTO Inventory(seller_id, product_id, quantity) VALUES (:seller_id, :product_id, :quantity)
'''), dict(seller_id=seller_id, product_id=product_id, quantity=quantity))
                return product_id
        except IntegrityError as error:
            raise ProductError(f'A product named "{name}" already exists. '
                               'Add a listing for it from the catalog instead.') from error

    @staticmethod
    def update(product_id, editor_id, name, category, description, price, image_url=None):
        """Only the product's creator may edit its catalog information."""
        name = ' '.join(name.split())
        try:
            with app.db.engine.begin() as connection:
                existing = Product._name_taken(connection, name, exclude_id=product_id)
                if existing:
                    raise ProductError(f'Another product is already named "{name}" (Product #{existing[0]}).')
                updated = connection.execute(text('''
UPDATE Products
SET name = :name, category = :category, description = :description, price = :price, image_url = :image_url
WHERE id = :product_id AND creator_id = :editor_id
'''), dict(name=name, category=category, description=description, price=price,
           image_url=image_url or None, product_id=product_id, editor_id=editor_id)).rowcount
                if not updated:
                    raise ProductError('Only the seller who created this product can edit it.')
        except IntegrityError as error:
            raise ProductError(f'Another product is already named "{name}".') from error

    @staticmethod
    def created_by(user_id):
        rows = app.db.execute('SELECT id FROM Products WHERE creator_id = :user_id', user_id=user_id)
        return {row[0] for row in rows}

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
