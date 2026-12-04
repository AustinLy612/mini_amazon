CART FINAL CONTRIBUTION — Ziyi Shen
Base: AustinLy612/mini_amazon, milestone3, 517b9455525aec59d5eea6e4c5a63b31e9474926

SCOPE
Only Cart implementation, Cart-scoped styles/templates, checkout confirmation,
Cart tests and a separate demo-data setup tool are changed. Shared base.html,
app.css, index.py, users.py, seller modules and their pages are unchanged.
No video is supplied. The report and guide cover only the Carts Guru contribution.

WHAT WORKS
Authenticated persistent cart, seller-specific add/update/remove, stock checks,
Decimal totals, CSRF-protected writes, shipping-address input, balance display,
atomic multi-seller checkout, order snapshots and buyer-owned confirmation.
The Cart page includes a small listing chooser so no Products page edit is needed.
The existing buyer purchase-history and seller-order modules read the same orders.

INSTALL / INTEGRATE
Apply Cart_Changes.patch to a clean compatible checkout (git apply --check first),
or copy the files in the Cart_Code folder into the matching repository paths.
The package contains changed/new files only, not a standalone repository.
Existing uncommitted work should be reviewed before copying overlapping files.
No new schema migration is required if the existing carts_schema.sql contract
is already installed. Do not rerun that bootstrap on a shared populated database.
Set the existing DB_* and SECRET_KEY configuration and run the normal Flask app.

Fresh standalone demo only:
1. Create a NEW EMPTY PostgreSQL database and set DB_HOST, DB_PORT, DB_USER,
   DB_PASSWORD and DB_NAME to it.
2. python tools/setup_cart_demo.py
3. flask --app amazon run --host 127.0.0.1 --port 8080
The setup tool refuses a schema containing Users. It must never reset your team's DB.
Fixtures: buyer.demo@example.com ($500), low.balance@example.com ($1),
seller.one@example.com and seller.two@example.com.
Development-only password for all fixture accounts: FinalDemo2026!

PRODUCT MODULE INTEGRATION (OPTIONAL, NOT APPLIED)
A product page can POST a CSRF-protected HTML form to:
/cart/items/<product_id>/<seller_id>
Fields: csrf_token, quantity (1–999), action=add.
The session determines buyer_id. Do not submit a price or buyer identity.
For an absolute quantity update omit action=add; quantity=0 removes a line.
POST /checkout fields: csrf_token, total (the reviewed decimal total),
shipping_address (1–500 characters). Backend recalculates and validates the total.
Mutations return 303 redirects. GET /api/cart remains read-only JSON.

VERIFICATION
python -m unittest discover -s tests -v
Set CART_TEST_URL to an isolated PostgreSQL SQLAlchemy URL to enable the eight
new integration tests. They create unique cart_test_* schemas and remove only
those schemas. A database role with CREATE SCHEMA permission is required.
Observed run: 60 tests, 46 passed, 14 skipped. Eight new integration tests used
PGlite through the PostgreSQL wire protocol; 38 existing tests used SQLite.
Native PostgreSQL concurrency and the 14 opt-in native tests were not run here.
Native test scripts may expect their original synthetic M3 fixture data; use their
documented separate database names, not this new Cart demo fixture database.

FILES
app/carts.py; app/models/cart.py; app/static/css/cart.css;
app/templates/cart.html; app/templates/carts/_product_icon.html;
app/templates/carts/confirmation.html; tests/test_cart.py;
tests/test_cart_checkout.py; tools/setup_cart_demo.py.
