Mini-Amazon - Final Submission
CompSci 316, Fall 2026 | Standard project option | Four-person team
Repository: https://github.com/AustinLy612/mini_amazon
Integrated branch: main (CODE.zip is an archive of main)

COMPLETE DEMO VIDEO
https://drive.google.com/file/d/1nQYcLCjvm0rL4EpYiJrFWabRAlgPvJxG/view?usp=sharing
Duration: approximately 11 minutes 26 seconds, with six chapters: guest browsing,
register/login/profile, authenticated buyer, authenticated seller, extras, wrap-up.

TEAM MEMBERS, ROLES, AND CONTRIBUTIONS
Leyang Han - Users Guru: registration/login/logout, SQL-backed purchase history
and buyer order details, the account page (profile update with case-insensitive
unique email, password change, balance deposit/withdraw) and the public user page.
Final integration: storefront search/filter/sort, product reviews, product
categories, descriptions and images, seller product creation and editing.
Tiancheng Yu - Products Guru: product-query design and the top-k most expensive
products query with input validation, price ordering, and results display.
Ziyi Shen - Carts Guru: persistent cart and wishlist, seller-specific cart
mutations, shipping-address input, atomic multi-seller checkout, stock/balance
validation, immutable order snapshots, and cart/checkout integration tests.
Zhiyuan Qi - Sellers Guru: inventory management, seller-specific order history,
per-item fulfillment, seller dashboard, shared-schema integration and testing.
REPORT.pdf lists every final feature with its status.

PROGRESS SINCE MILESTONE 3
- Cart mutations and a SERIALIZABLE multi-seller checkout; shop and wishlist
  actions connected to product-specific seller selection; unified layout.
- Storefront keyword search (name/description/category), category, price-range,
  rating and in-stock filters, six sort orders and pagination.
- Product categories, descriptions and images; product reviews (one per user,
  edit/delete, verified-purchase badge, rating summary).
- Account page: profile, password and balance; public user pages.
- Sellers create new catalog products; a product's creator can edit it.

IMPLEMENTATION LOCATIONS
Users: app/users.py (register/login/logout); app/account.py and
  app/templates/account.html (profile, password, balance); app/profiles.py and
  app/templates/profile.html (public user page); app/models/user.py;
  app/milestone3.py, app/models/order.py, app/templates/milestone3/ (purchases).
Products: app/index.py and app/models/product.py (search, filters, sorting,
  pagination, product page, create/edit); app/templates/index.html, product.html;
  app/static/img/categories/ (category images).
Reviews: app/reviews.py; app/models/review.py; app/templates/_stars.html.
Carts: app/carts.py; app/models/cart.py; app/templates/cart.html;
  app/templates/carts/; app/wishlist.py; app/models/wishlist.py.
Sellers: app/sellers.py; app/models/seller.py; app/templates/sellers/.
Schema: db/create.sql, carts_schema.sql, sellers_schema.sql,
  wishlist_schema.sql, final_features.sql, milestone3_indexes.sql.
More detail: docs/final/README.md.

RUN THE FINAL VERSION
Use Python 3.11 or 3.12 and PostgreSQL. Unzip CODE.zip and enter mini_amazon.
Create a virtual environment: python -m venv .venv
Activate it (Windows): .venv\Scripts\Activate.ps1
Activate it (macOS/Linux): source .venv/bin/activate
Install dependencies: python -m pip install -r requirements.txt
Set DB_HOST, DB_PORT, DB_USER, DB_PASSWORD and SECRET_KEY.
Create and seed a NEW database (the tool refuses an existing one):
  python tools/setup_final_demo.py --database mini_amazon_final_demo
Set DB_NAME=mini_amazon_final_demo, then run:
  python -m flask --app amazon run --host 127.0.0.1 --port 8080
Open: http://127.0.0.1:8080/
(Or run python tools/run_final_demo.py, which serves it on port 5080.)
The setup tool applies every schema file, including db/final_features.sql.
The old skeleton-only db/setup.sh is not the final setup path.

Synthetic demonstration accounts (local demo only):
  buyer.demo@example.com: buyer, initial balance $500
  seller.one@example.com and seller.two@example.com: demo sellers
  sam.reviewer@example.com, priya.reviewer@example.com,
  chris.reviewer@example.com: reviewers with past orders
  Password for these accounts: FinalDemo2026!
The seed has 29 products in 8 categories, 8 orders and 20 reviews.
Newly registered accounts start with $0; use Account > Add funds to top up.

VERIFICATION
python -m pytest -q runs 56 tests on SQLite (23 PostgreSQL tests skip).
With the opt-in PostgreSQL suites enabled (CART_TEST_URL, SELLERS_POSTGRES_TEST
and SELLERS_TEST_DB, M3_POSTGRES_TEST and M3_TEST_DB), all 79 tests pass on
PostgreSQL 16.15 with no skips.
No virtual environments, local credentials, database storage, or video binary
are included in CODE.zip. The video is accessed through the link above.
