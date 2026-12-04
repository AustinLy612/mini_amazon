"""Create a NEW database with the final schema and synthetic demo data for the final video.

Usage (refuses to touch an existing database):
    python tools/setup_final_demo.py --database mini_amazon_final_demo
Connection settings come from DB_HOST, DB_PORT, DB_USER and DB_PASSWORD.
All accounts are synthetic; the shared development-only password is DEMO_PASSWORD.
"""
import argparse
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from werkzeug.security import generate_password_hash

from tools.setup_sellers import ROOT, execute_sql

DEMO_PASSWORD = 'FinalDemo2026!'

USERS = [  # key, email, first, last, address, balance
    ('morgan', 'seller.one@example.com', 'Morgan', 'Reyes', '17 Market Street, Durham, NC 27701', 250),
    ('taylor', 'seller.two@example.com', 'Taylor', 'Brooks', '24 Main Street, Raleigh, NC 27601', 180),
    ('jordan', 'buyer.demo@example.com', 'Jordan', 'Avery', '316 Demo Lane, Durham, NC 27708', 500),
    ('sam', 'sam.reviewer@example.com', 'Sam', 'Patel', '9 Elm Street, Chapel Hill, NC 27514', 300),
    ('priya', 'priya.reviewer@example.com', 'Priya', 'Nair', '41 Oak Avenue, Cary, NC 27511', 300),
    ('chris', 'chris.reviewer@example.com', 'Chris', 'Walker', '5 Pine Road, Durham, NC 27705', 300),
]

# name, category, price, description, available, {seller: quantity}
PRODUCTS = [
    ('Ceramic Everyday Mug', 'Home & Kitchen', '18.00', 'A 12 oz stoneware mug with a matte glaze. Dishwasher and microwave safe.', True, {'morgan': 24, 'taylor': 10}),
    ('Cotton Throw Blanket', 'Home & Kitchen', '64.00', 'Soft woven cotton throw, 50 x 60 inches, with knotted fringe.', True, {'morgan': 8}),
    ('Cast Iron Skillet', 'Home & Kitchen', '45.00', 'Pre-seasoned 10-inch cast iron skillet for stovetop, oven and grill.', True, {'taylor': 6}),
    ('Bamboo Cutting Board', 'Home & Kitchen', '22.00', 'Reversible bamboo board with a juice groove and easy-grip handles.', True, {'morgan': 15}),
    ('Glass Storage Jars', 'Home & Kitchen', '29.00', 'Set of four airtight glass jars with bamboo lids for pantry staples.', True, {'morgan': 12, 'taylor': 9}),
    ('Weekend Coffee Set', 'Home & Kitchen', '42.00', 'Pour-over dripper, carafe and two cups. Discontinued by the manufacturer.', False, {'morgan': 0}),
    ('Oak Desk Organizer', 'Office', '36.00', 'Solid oak tray with compartments for pens, notes and a phone.', True, {'morgan': 10, 'taylor': 4}),
    ('Minimal Wall Clock', 'Office', '32.00', 'Silent sweep 12-inch wall clock with a clean white face.', True, {'taylor': 7}),
    ('Ergonomic Mouse Pad', 'Office', '15.00', 'Memory-foam wrist rest with a smooth, non-slip base.', True, {'morgan': 30}),
    ('Monitor Riser Stand', 'Office', '49.00', 'Raises your screen 4 inches and frees desk space underneath.', True, {'morgan': 5, 'taylor': 3}),
    ('Softcover Daily Journal', 'Books & Stationery', '12.00', 'Dotted A5 journal with 192 pages of 100 gsm paper.', True, {'morgan': 40}),
    ('Fountain Pen Starter Kit', 'Books & Stationery', '27.00', 'Steel-nib fountain pen with converter and five ink cartridges.', True, {'taylor': 0}),
    ('Weekly Planner 2027', 'Books & Stationery', '16.00', 'Undated-friendly weekly layout with monthly goal pages.', True, {'morgan': 25, 'taylor': 12}),
    ('Watercolor Sketchbook', 'Books & Stationery', '21.00', 'Cold-press 300 gsm paper that handles washes without buckling.', True, {'taylor': 11}),
    ('Amber Reading Light', 'Electronics', '48.00', 'Warm LED clip-on lamp with three brightness levels and USB-C charging.', True, {'morgan': 9, 'taylor': 2}),
    ('Wireless Earbuds', 'Electronics', '79.00', 'Bluetooth 5.3 earbuds with 24-hour battery life in the case.', True, {'taylor': 14}),
    ('USB-C Charging Hub', 'Electronics', '39.00', 'Four-port 65 W charging hub for laptops, tablets and phones.', True, {'morgan': 18}),
    ('Portable Bluetooth Speaker', 'Electronics', '58.00', 'Water-resistant speaker with 12 hours of playtime.', True, {'taylor': 1}),
    ('Travel Water Bottle', 'Outdoors', '28.00', 'Insulated 20 oz steel bottle that keeps drinks cold for 24 hours.', True, {'morgan': 20, 'taylor': 16}),
    ('Camping Lantern', 'Outdoors', '34.00', 'Rechargeable LED lantern with a fold-out hanging hook.', True, {'morgan': 0, 'taylor': 0}),
    ('Trail Daypack', 'Outdoors', '65.00', 'Lightweight 20-liter pack with a padded laptop sleeve.', True, {'taylor': 5}),
    ('Packable Rain Jacket', 'Clothing', '89.00', 'Waterproof shell that folds into its own pocket.', True, {'taylor': 6}),
    ('Merino Wool Socks', 'Clothing', '19.00', 'Two pairs of cushioned merino socks for hiking or everyday wear.', True, {'morgan': 35}),
    ('Linen Market Tote', 'Clothing', '24.00', 'Sturdy linen tote with an inside pocket and long handles.', True, {'morgan': 14, 'taylor': 8}),
    ('Single-Origin Coffee Beans', 'Grocery', '17.00', '12 oz of medium-roast whole beans with notes of cocoa and cherry.', True, {'morgan': 22, 'taylor': 10}),
    ('Loose Leaf Green Tea', 'Grocery', '14.00', 'Fifty servings of Japanese sencha in a resealable tin.', True, {'taylor': 18}),
    ('Dark Chocolate Sampler', 'Grocery', '23.00', 'Six 70% cacao bars from small-batch makers.', True, {'morgan': 9}),
    ('Wooden Puzzle Set', 'Toys & Games', '26.00', 'Three interlocking wooden brain teasers in a gift box.', True, {'taylor': 7}),
    ('Strategy Card Game', 'Toys & Games', '31.00', 'A 30-minute card game for two to five players.', True, {}),
]

# reviewer, product, rating, body, days_ago
REVIEWS = [
    ('sam', 'Ceramic Everyday Mug', 5, 'Perfect weight and keeps coffee warm. I bought a second one.', 20),
    ('priya', 'Ceramic Everyday Mug', 4, 'Lovely glaze. Slightly smaller than I expected.', 12),
    ('chris', 'Ceramic Everyday Mug', 5, 'My go-to morning mug now.', 4),
    ('sam', 'Amber Reading Light', 5, 'Warm light that is easy on the eyes at night.', 18),
    ('priya', 'Amber Reading Light', 4, 'Great lamp; the clip could be a little stronger.', 9),
    ('chris', 'Wireless Earbuds', 3, 'Good sound, but the case scratches easily.', 15),
    ('sam', 'Wireless Earbuds', 4, 'Battery life is as advertised.', 6),
    ('priya', 'Travel Water Bottle', 5, 'Ice was still there the next afternoon.', 21),
    ('chris', 'Travel Water Bottle', 5, 'Fits my bike cage and car cup holder.', 3),
    ('sam', 'Oak Desk Organizer', 4, 'Solid wood and tidy design.', 11),
    ('chris', 'Oak Desk Organizer', 2, 'Arrived with a scratch on one side.', 8),
    ('priya', 'Single-Origin Coffee Beans', 5, 'Fresh roast date and a really smooth cup.', 14),
    ('sam', 'Single-Origin Coffee Beans', 4, 'Nice chocolate notes.', 2),
    ('chris', 'Cotton Throw Blanket', 5, 'Soft and the perfect size for the couch.', 19),
    ('priya', 'Softcover Daily Journal', 4, 'Fountain-pen friendly paper.', 10),
    ('sam', 'Trail Daypack', 3, 'Comfortable, though the side pockets are tight.', 7),
    ('chris', 'Dark Chocolate Sampler', 5, 'Every bar was a winner. Great gift.', 5),
    ('priya', 'Packable Rain Jacket', 4, 'Kept me dry on a rainy hike.', 13),
    ('sam', 'Loose Leaf Green Tea', 5, 'Grassy and sweet. Lasts a long time.', 16),
    ('chris', 'USB-C Charging Hub', 4, 'Charges my laptop and phone together.', 1),
]

# buyer, days_ago, [(product, seller, quantity, fulfilled)]
ORDERS = [
    ('sam', 22, [('Ceramic Everyday Mug', 'morgan', 2, True), ('Amber Reading Light', 'morgan', 1, True)]),
    ('priya', 15, [('Travel Water Bottle', 'morgan', 1, True), ('Single-Origin Coffee Beans', 'taylor', 2, True)]),
    ('chris', 9, [('Ceramic Everyday Mug', 'taylor', 1, True), ('Cotton Throw Blanket', 'morgan', 1, True)]),
    ('sam', 8, [('Wireless Earbuds', 'taylor', 1, True), ('Oak Desk Organizer', 'morgan', 1, True)]),
    ('jordan', 6, [('Softcover Daily Journal', 'morgan', 3, True), ('Loose Leaf Green Tea', 'taylor', 1, True)]),
    ('chris', 4, [('Dark Chocolate Sampler', 'morgan', 2, True), ('Travel Water Bottle', 'taylor', 1, False)]),
    ('jordan', 2, [('USB-C Charging Hub', 'morgan', 1, False), ('Weekly Planner 2027', 'taylor', 2, True)]),
    ('priya', 1, [('Ergonomic Mouse Pad', 'morgan', 2, False)]),
]


def seed(connection):
    for name in ('create.sql', 'carts_schema.sql', 'sellers_schema.sql', 'final_features.sql'):
        execute_sql(connection, ROOT / 'db' / name)
    password = generate_password_hash(DEMO_PASSWORD)
    users = {}
    for key, email, first, last, address, balance in USERS:
        users[key] = connection.execute(text('''
INSERT INTO Users(email, password, firstname, lastname, address, balance)
VALUES (:email, :password, :first, :last, :address, :balance) RETURNING id
'''), dict(email=email, password=password, first=first, last=last, address=address,
           balance=balance)).scalar_one()
    products = {}
    for name, category, price, description, available, stock in PRODUCTS:
        products[name] = connection.execute(text('''
INSERT INTO Products(name, price, available, category, description, creator_id)
VALUES (:name, :price, :available, :category, :description, :creator) RETURNING id
'''), dict(name=name, price=price, available=available, category=category, description=description,
           # The first seller listed for a product created it and may edit its details.
           creator=users[next(iter(stock))] if stock else users['morgan'])).scalar_one()
        for seller, quantity in stock.items():
            connection.execute(text('INSERT INTO Inventory(seller_id, product_id, quantity) VALUES (:s, :p, :q)'),
                               dict(s=users[seller], p=products[name], q=quantity))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    prices = {name: price for name, _, price, *_ in PRODUCTS}
    for buyer, days, lines in ORDERS:
        placed = now - timedelta(days=days, hours=3)
        first, last, address = next((u[2], u[3], u[4]) for u in USERS if u[0] == buyer)
        order_id = connection.execute(text('''
INSERT INTO Orders(buyer_id, placed_at, buyer_name_snapshot, shipping_address_snapshot)
VALUES (:b, :placed, :name, :address) RETURNING id
'''), dict(b=users[buyer], placed=placed, name=f'{first} {last}', address=address)).scalar_one()
        for product, seller, quantity, fulfilled in lines:
            connection.execute(text('''
INSERT INTO OrderItems(order_id, seller_id, product_id, product_name_snapshot, quantity, unit_price, fulfilled_at)
VALUES (:o, :s, :p, :n, :q, :price, :fulfilled)
'''), dict(o=order_id, s=users[seller], p=products[product], n=product, q=quantity, price=prices[product],
           fulfilled=placed + timedelta(days=1) if fulfilled else None))
    for reviewer, product, rating, body, days in REVIEWS:
        stamp = now - timedelta(days=days)
        connection.execute(text('''
INSERT INTO ProductReviews(user_id, product_id, rating, body, created_at, updated_at)
VALUES (:u, :p, :r, :b, :t, :t)
'''), dict(u=users[reviewer], p=products[product], r=rating, b=body, t=stamp))
    return users, products


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default='mini_amazon_final_demo')
    args = parser.parse_args()
    if not args.database.replace('_', '').isalnum():
        raise SystemExit('Database names may contain only letters, digits and underscores.')
    settings = dict(username=os.environ['DB_USER'], password=os.environ.get('DB_PASSWORD') or None,
                    host=os.environ['DB_HOST'], port=int(os.environ['DB_PORT']))
    admin = create_engine(URL.create('postgresql+psycopg2', database='postgres', **settings),
                          isolation_level='AUTOCOMMIT')
    with admin.connect() as connection:
        if connection.execute(text('SELECT 1 FROM pg_database WHERE datname = :d'), dict(d=args.database)).first():
            raise SystemExit(f'Database {args.database} already exists. No changes made.')
        connection.execute(text(f'CREATE DATABASE "{args.database}"'))
    admin.dispose()
    engine = create_engine(URL.create('postgresql+psycopg2', database=args.database, **settings))
    with engine.begin() as connection:
        users, products = seed(connection)
    engine.dispose()
    print(f'Created {args.database}: {len(users)} users, {len(products)} products, '
          f'{len(ORDERS)} orders, {len(REVIEWS)} reviews.')
    print('Synthetic accounts: seller.one@example.com, seller.two@example.com, buyer.demo@example.com')
    print(f'Development-only password: {DEMO_PASSWORD}')


if __name__ == '__main__':
    main()
