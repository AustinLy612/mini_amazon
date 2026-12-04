"""Storefront search/filter/sort, reviews, account profile and seller product creation."""

from decimal import Decimal
import re
import unittest

from sqlalchemy import text
from werkzeug.security import check_password_hash, generate_password_hash

import test_sellers
from final_schema import add_final_schema


TOKEN = re.compile(rb'name="(?:[a-z]+-)?csrf_token"[^>]*value="([^"]+)"')


class FinalFeatureTests(unittest.TestCase):
    tearDown = test_sellers.SellerTests.tearDown
    login = test_sellers.SellerTests.login
    scalar = test_sellers.SellerTests.scalar

    def setUp(self):
        test_sellers.SellerTests.setUp(self)
        with self.app.db.engine.begin() as c:
            add_final_schema(c)
            c.execute(text("UPDATE Products SET category='Grocery', description='Loose leaf black tea' WHERE id=10"))
            c.execute(text("UPDATE Products SET category='Grocery', description='Whole bean coffee' WHERE id=11"))
            c.execute(text("""INSERT INTO Products(id,name,price,available,category,description) VALUES
                (20,'Oak Desk Organizer',36.00,1,'Office','Solid oak tray'),
                (21,'Amber Reading Light',48.00,1,'Electronics','Warm LED lamp'),
                (22,'Trail Water Bottle',28.00,1,'Outdoors','Insulated steel')"""))
            c.execute(text('INSERT INTO Inventory VALUES (3,20,4),(4,21,2),(3,22,0)'))
            c.execute(text("""INSERT INTO ProductReviews(user_id,product_id,rating,body) VALUES
                (1,21,5,'Bright and warm'),(2,21,4,'Nice light'),(1,20,2,'Scratched')"""))
            c.execute(text('UPDATE Users SET password=:p'), {'p': generate_password_hash('old-password-1')})
        self.client = self.app.test_client()

    def token(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        return TOKEN.search(response.data).group(1).decode()

    def ids(self, **query):
        html = self.client.get('/', query_string=query).data.decode()
        return [int(x) for x in re.findall(r'<h3><a href="/products/(\d+)"', html)]

    # Storefront -----------------------------------------------------------------
    def test_guest_can_search_filter_and_sort(self):
        self.assertEqual(sorted(self.ids()), [10, 11, 20, 21, 22])  # product 12 is unavailable
        self.assertEqual(self.ids(q='OAK'), [20])
        self.assertEqual(self.ids(q='led lamp'), [21])  # description match
        self.assertEqual(sorted(self.ids(category='Grocery')), [10, 11])
        self.assertEqual(sorted(self.ids(min_price='20', max_price='40')), [20, 22])
        self.assertEqual(sorted(self.ids(in_stock='1')), [10, 20, 21])
        self.assertEqual(self.ids(min_rating='4'), [21])
        self.assertEqual(self.ids(sort='price_asc'), [11, 10, 22, 20, 21])
        self.assertEqual(self.ids(sort='price_desc'), [21, 20, 22, 10, 11])
        self.assertEqual(self.ids(sort='rating')[:2], [21, 20])

    def test_search_input_is_literal_and_injection_safe(self):
        for attack in ["' OR 1=1 --", "'; DROP TABLE Products; --", '%', '_']:
            self.assertEqual(self.ids(q=attack), [], attack)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM Products'), 6)
        page = self.client.get('/', query_string={'q': '<script>x</script>'}).data
        self.assertIn(b'&lt;script&gt;x&lt;/script&gt;', page)
        self.assertNotIn(b'<script>x</script>', page)

    def test_invalid_filters_are_reported_and_ignored(self):
        page = self.client.get('/?min_price=abc&max_price=-1&sort=DROP&category=Nope').data
        self.assertIn(b'Minimum price must be a number', page)
        self.assertIn(b'Maximum price must be a number', page)
        self.assertIn(b'Choose a category from the list', page)
        self.assertEqual(len(self.ids(min_price='abc')), 5)
        self.assertIn(b'cannot be greater than maximum', self.client.get('/?min_price=50&max_price=10').data)

    def test_pagination(self):
        with self.app.db.engine.begin() as c:
            for i in range(30, 45):
                c.execute(text("INSERT INTO Products(id,name,price,available,category,description) VALUES (:i, :n, 1.00, 1, 'General', '')"),
                          {'i': i, 'n': f'Bulk item {i}'})
        first, second = self.ids(sort='newest'), self.ids(sort='newest', page='2')
        self.assertEqual(len(first), 9)
        self.assertFalse(set(first) & set(second))
        self.assertIn(b'Showing 10\xe2\x80\x9318 of 20 products', self.client.get('/?sort=newest&page=2').data)

    # Reviews --------------------------------------------------------------------
    def test_guest_sees_reviews_but_cannot_post(self):
        page = self.client.get('/products/21').data
        self.assertIn(b'Bright and warm', page)
        self.assertIn(b'4.5', page)
        self.assertIn(b'Log in to write a review', page)
        response = self.client.post('/products/21/reviews', data={'rating': '5', 'body': 'x'})
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.location)

    def test_buyer_creates_updates_and_deletes_one_review(self):
        self.login(2)
        token = self.token('/products/10')
        self.client.post('/products/10/reviews', data={'csrf_token': token, 'rating': '4', 'body': 'Good <b>tea</b>'})
        self.client.post('/products/10/reviews', data={'csrf_token': token, 'rating': '5', 'body': 'Even better'})
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM ProductReviews WHERE user_id=2 AND product_id=10'), 1)
        self.assertEqual(self.scalar('SELECT rating FROM ProductReviews WHERE user_id=2 AND product_id=10'), 5)
        page = self.client.get('/products/10').data
        self.assertIn(b'Verified purchase', page)  # buyer 2 ordered product 10
        self.assertIn(b'Update review', page)
        self.client.post('/products/10/reviews/delete', data={'csrf_token': token})
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM ProductReviews WHERE user_id=2 AND product_id=10'), 0)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM ProductReviews WHERE user_id=2'), 1)  # other review kept

    def test_review_validation_seller_rule_and_escaping(self):
        self.login(2)
        token = self.token('/products/11')
        for data in [{'rating': '6', 'body': 'x'}, {'rating': '', 'body': 'x'}, {'rating': '3', 'body': '   '}]:
            self.client.post('/products/11/reviews', data=dict(data, csrf_token=token))
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM ProductReviews WHERE product_id=11'), 0)
        self.client.post('/products/11/reviews', data={'csrf_token': token, 'rating': '3',
                                                       'body': '<script>alert(1)</script>'})
        self.assertIn(b'&lt;script&gt;alert(1)&lt;/script&gt;', self.client.get('/products/11').data)
        self.login(3)  # seller 3 lists product 10
        page = self.client.post('/products/10/reviews', data={'csrf_token': self.token('/products/10'),
                                                              'rating': '5', 'body': 'My own!'},
                                follow_redirects=True).data
        self.assertIn(b'Sellers cannot review a product they sell', page)

    # Account --------------------------------------------------------------------
    def test_guest_is_redirected_from_account(self):
        for path in ['/account', '/cart', '/account/purchases', '/seller/inventory', '/wishlist']:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn('/login', response.location, path)

    def test_profile_update_and_duplicate_email(self):
        self.login(1)
        token = self.token('/account')
        form = {'profile-csrf_token': token, 'profile-firstname': "O'Brien", 'profile-lastname': 'Buyer',
                'profile-email': 'SELLER@example.com', 'profile-address': '1 Main St'}
        response = self.client.post('/account/profile', data=form)
        self.assertEqual(response.status_code, 422)
        self.assertIn(b'already used by another account', response.data)
        self.assertEqual(self.scalar('SELECT email FROM Users WHERE id=1'), 'buyer@example.com')
        response = self.client.post('/account/profile', data=dict(form, **{'profile-email': 'not-an-email'}))
        self.assertIn(b'Invalid email address', response.data)
        response = self.client.post('/account/profile', data=dict(form, **{'profile-email': 'New.Buyer@Example.com'}))
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.scalar('SELECT email FROM Users WHERE id=1'), 'new.buyer@example.com')
        self.assertEqual(self.scalar('SELECT firstname FROM Users WHERE id=1'), "O'Brien")

    def test_change_password(self):
        self.login(1)
        token = self.token('/account')
        bad = self.client.post('/account/password', data={'password-csrf_token': token,
                                                          'password-current_password': 'wrong',
                                                          'password-new_password': 'new-password-2',
                                                          'password-confirm': 'new-password-2'})
        self.assertIn(b'current password is incorrect', bad.data)
        short = self.client.post('/account/password', data={'password-csrf_token': token,
                                                            'password-current_password': 'old-password-1',
                                                            'password-new_password': 'short',
                                                            'password-confirm': 'short'})
        self.assertIn(b'Password must be 8 to 128 characters', short.data)
        ok = self.client.post('/account/password', data={'password-csrf_token': token,
                                                         'password-current_password': 'old-password-1',
                                                         'password-new_password': 'new-password-2',
                                                         'password-confirm': 'new-password-2'})
        self.assertEqual(ok.status_code, 303)
        self.assertTrue(check_password_hash(self.scalar('SELECT password FROM Users WHERE id=1'), 'new-password-2'))

    def test_balance_deposit_and_withdraw_limits(self):
        self.login(5)  # balance 0
        token = self.token('/account')
        post = lambda amount, button: self.client.post('/account/balance', data={
            'balance-csrf_token': token, 'balance-amount': amount, 'balance-' + button: '1'})
        self.assertEqual(post('25.50', 'deposit').status_code, 303)
        self.assertEqual(Decimal(str(self.scalar('SELECT balance FROM Users WHERE id=5'))), Decimal('25.50'))
        self.assertIn(b'cannot withdraw more', post('30', 'withdraw').data)
        for amount in ['abc', '-5', '0', '1.234']:
            self.assertEqual(post(amount, 'deposit').status_code, 422, amount)
        self.assertEqual(post('5.50', 'withdraw').status_code, 303)
        self.assertEqual(Decimal(str(self.scalar('SELECT balance FROM Users WHERE id=5'))), Decimal('20.00'))

    def test_register_validation_and_case_insensitive_duplicates(self):
        token = self.token('/register')
        base = {'csrf_token': token, 'firstname': 'Robert', 'lastname': "'); DROP TABLE Users;--",
                'password': 'long-enough-1', 'password2': 'long-enough-1'}
        self.assertIn(b'Invalid email address', self.client.post('/register', data=dict(base, email='bad-email')).data)
        self.assertIn(b'Already a user', self.client.post('/register', data=dict(base, email='BUYER@example.com')).data)
        self.assertIn(b'Password must be 8 to 128', self.client.post('/register', data=dict(base, email='a@b.co', password='x',
                                                                               password2='x')).data)
        response = self.client.post('/register', data=dict(base, email='Robert@Example.com'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.scalar("SELECT lastname FROM Users WHERE email='robert@example.com'"),
                         "'); DROP TABLE Users;--")
        token = self.token('/login')
        self.assertEqual(self.client.post('/login', data={'csrf_token': token, 'email': 'robert@example.com',
                                                          'password': 'wrong'}).status_code, 302)
        self.assertIn(b'Invalid email or password', self.client.get('/login').data)

    # Seller product creation ----------------------------------------------------
    def test_seller_creates_product_and_cannot_duplicate_it(self):
        self.login(4)
        token = self.token('/seller/products/new')
        form = {'csrf_token': token, 'name': 'Maple  Cutting Board', 'category': 'Home & Kitchen',
                'description': 'End grain', 'price': '39.99', 'quantity': '6'}
        self.assertEqual(self.client.post('/seller/products/new', data=form).status_code, 303)
        pid = self.scalar("SELECT id FROM Products WHERE name='Maple Cutting Board'")
        self.assertEqual(self.scalar('SELECT quantity FROM Inventory WHERE seller_id=4 AND product_id=:p', {'p': pid}), 6)
        again = self.client.post('/seller/products/new', data=dict(form, name='maple cutting board'))
        self.assertEqual(again.status_code, 409)
        self.assertIn(b'already exists', again.data)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM Products WHERE LOWER(name)='maple cutting board'"), 1)
        self.assertEqual(self.client.post('/seller/products/new', data=dict(form, name='X', price='0')).status_code, 422)


    def test_card_forms_are_not_nested_inside_the_filter_form(self):
        self.login(1)
        html = self.client.get('/').data.decode()
        self.assertRegex(html, r'<form id="filters"[^>]*></form>')  # empty: controls use form="filters"
        depth = 0
        for tag in re.findall(r'<(/?)form\b', html):
            depth += -1 if tag else 1
            self.assertLessEqual(depth, 1, 'nested <form> elements are dropped by browsers')
        self.assertIn('action="/cart/items/21/4"', html)  # single-seller card adds directly
        self.assertIn('Add to Wishlist', html)

    # Product images and creator-only editing ------------------------------------------
    def test_every_product_has_an_image(self):
        with self.app.db.engine.begin() as c:
            c.execute(text("UPDATE Products SET image_url='https://img.example.com/lamp.jpg' WHERE id=21"))
        html = self.client.get('/').data.decode()
        self.assertIn('src="https://img.example.com/lamp.jpg"', html)
        self.assertIn('src="/static/img/categories/office.svg"', html)  # category fallback
        self.assertIn('src="/static/img/categories/office.svg" alt="Oak Desk Organizer"',
                      self.client.get('/products/20').data.decode())
        self.assertEqual(self.client.get('/static/img/categories/home-kitchen.svg').status_code, 200)

    def test_creator_edits_product_and_others_cannot(self):
        self.login(4)
        token = self.token('/seller/products/new')
        form = {'csrf_token': token, 'name': 'Walnut Tray', 'category': 'Home & Kitchen',
                'description': 'Small tray', 'price': '30.00', 'quantity': '3',
                'image_url': 'https://img.example.com/tray.jpg'}
        self.assertEqual(self.client.post('/seller/products/new', data=form).status_code, 303)
        pid = self.scalar("SELECT id FROM Products WHERE name='Walnut Tray'")
        self.assertEqual(self.scalar('SELECT creator_id FROM Products WHERE id=:p', {'p': pid}), 4)
        self.assertIn(b'Edit product details', self.client.get(f'/products/{pid}').data)
        self.assertIn(f'/seller/products/{pid}/edit'.encode(), self.client.get('/seller/inventory').data)

        path = f'/seller/products/{pid}/edit'
        edit = {'csrf_token': self.token(path), 'name': 'Walnut Serving Tray', 'category': 'Home & Kitchen',
                'description': 'Hand-oiled walnut', 'price': '34.50', 'image_url': ''}
        self.assertEqual(self.client.post(path, data=edit).status_code, 303)
        row = self.app.db.execute('SELECT name, price, description, image_url FROM Products WHERE id=:p', p=pid)[0]
        self.assertEqual((row[0], str(row[1]), row[2], row[3]),
                         ('Walnut Serving Tray', '34.5', 'Hand-oiled walnut', None))
        # Name clash with another product, unsafe image URL, and bad price are rejected.
        self.assertEqual(self.client.post(path, data=dict(edit, name='oak desk organizer')).status_code, 409)
        bad = self.client.post(path, data=dict(edit, image_url='javascript:alert(1)'))
        self.assertEqual(bad.status_code, 422)
        self.assertIn(b'starting with http', bad.data)
        self.assertEqual(self.client.post(path, data=dict(edit, price='-1')).status_code, 422)
        self.assertEqual(self.scalar('SELECT name FROM Products WHERE id=:p', {'p': pid}), 'Walnut Serving Tray')

        self.login(3)  # another seller
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertNotIn(b'Edit product details', self.client.get(f'/products/{pid}').data)
        self.assertEqual(self.client.get('/seller/products/20/edit').status_code, 403)  # no creator recorded
        self.assertEqual(self.client.get('/seller/products/999/edit').status_code, 404)
        self.client.get('/logout')
        self.assertEqual(self.client.get(path).status_code, 302)  # guests go to login

    # Public user view -------------------------------------------------------------
    def test_public_profile_for_seller_and_buyer(self):
        with self.app.db.engine.begin() as c:
            c.execute(text("INSERT INTO ProductReviews(user_id,product_id,rating,body) VALUES (1,10,4,'Tasty tea')"))
        seller = self.client.get('/users/3').data.decode()  # guests may view
        self.assertIn('Seller One', seller)
        self.assertIn('ACCOUNT #3', seller)
        self.assertIn('seller@example.com', seller)
        self.assertIn('Seller address', seller)
        self.assertIn('Oak Desk Organizer', seller)         # in-stock listing
        self.assertNotIn('Trail Water Bottle', seller)      # zero stock is hidden
        self.assertIn('Tasty tea', seller)                  # buyer 1 bought product 10 from seller 3
        buyer = self.client.get('/users/1').data.decode()
        self.assertIn('Buyer One', buyer)
        self.assertNotIn('buyer@example.com', buyer)        # non-sellers keep email/address private
        self.assertNotIn('New address', buyer)
        self.assertIn('Bright and warm', buyer)             # reviews written by this user
        self.assertEqual(self.client.get('/users/999').status_code, 404)
        self.assertIn(b'/users/3', self.client.get('/products/20').data)  # offers link to the seller


if __name__ == '__main__':
    unittest.main()
