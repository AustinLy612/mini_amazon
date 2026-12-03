# Final submission — features added for the final demo

## New functionality

| Area | What | Where |
|---|---|---|
| Storefront | Keyword search (name, description, category; case-insensitive, LIKE wildcards escaped), category / price-range / minimum-rating / in-stock filters, six sort orders, pagination (9 per page), server-side validation of every filter | `app/index.py`, `Product.search` in `app/models/product.py`, `app/templates/index.html` |
| Product page | Category, description, rating summary with star distribution, disabled offers for out-of-stock sellers | `app/templates/product.html` |
| Reviews | One review per user and product (create, edit, delete), 1–5 stars, 1–1,000 characters, verified-purchase badge from real orders, sellers cannot review products they sell, guests are redirected to login | `app/reviews.py`, `app/models/review.py` |
| Account | Profile update (case-insensitive unique email), password change (current password required, 8–128 characters), deposit / withdraw balance (never below zero) | `app/account.py`, `User.*` in `app/models/user.py`, `app/templates/account.html` |
| Registration | Email length limit, password 8–128 characters, emails stored lowercase and compared case-insensitively, server-side validation shown (`novalidate`) | `app/users.py`, `app/templates/register.html` |
| Seller | Create a brand-new catalog product with its first listing in one transaction; duplicate names (any capitalization) are rejected | `sellers.new_product`, `Product.create` |

Schema changes are additive and re-runnable: `db/final_features.sql`
(`Products.category`, `Products.description`, `ProductReviews`).

## Tests

```
python -m pytest -q
```
`tests/test_final_features.py` covers search/filter/sort/pagination, injection-safe search input,
reviews, profile/email/password/balance, registration validation, seller product creation and the
storefront form structure (53 passed, 23 PostgreSQL-only tests skipped without a configured DB).

## Demo database

```
python tools/setup_final_demo.py --database mini_amazon_final_demo   # refuses an existing database
python tools/run_final_demo.py                                        # http://127.0.0.1:5080
```
`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` select the PostgreSQL server. All accounts are
synthetic (`seller.one@example.com`, `seller.two@example.com`, `buyer.demo@example.com`, three
reviewer accounts) and share the development-only password printed by the setup tool.
