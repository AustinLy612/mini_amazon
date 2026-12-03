"""SQLite versions of db/final_features.sql for route tests."""
from decimal import Decimal
import sqlite3

from sqlalchemy import text

# Production uses psycopg2's Decimal support; SQLite needs an explicit adapter.
sqlite3.register_adapter(Decimal, str)


def add_final_schema(connection):
    connection.execute(text("ALTER TABLE Products ADD COLUMN category TEXT NOT NULL DEFAULT 'General'"))
    connection.execute(text("ALTER TABLE Products ADD COLUMN description TEXT NOT NULL DEFAULT ''"))
    connection.execute(text('''CREATE TABLE ProductReviews (
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
        rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5), body TEXT NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (user_id, product_id))'''))
    # Review badges read real orders; minimal fixtures may not define them.
    connection.execute(text('''CREATE TABLE IF NOT EXISTS Orders (id INTEGER PRIMARY KEY, buyer_id INTEGER,
        placed_at TIMESTAMP, buyer_name_snapshot TEXT, shipping_address_snapshot TEXT)'''))
    connection.execute(text('''CREATE TABLE IF NOT EXISTS OrderItems (id INTEGER PRIMARY KEY, order_id INTEGER,
        seller_id INTEGER, product_id INTEGER, product_name_snapshot TEXT, quantity INTEGER,
        unit_price NUMERIC, fulfilled_at TIMESTAMP)'''))
