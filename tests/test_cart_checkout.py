"""Opt-in Cart integration tests. Uses unique schemas, never resets shared tables.
Set CART_TEST_URL to an isolated PostgreSQL database before running.
PGlite verifies SQL and sequential transactions, not native concurrent locking.
"""
import os,re,uuid,unittest
from decimal import Decimal
from sqlalchemy import create_engine,text,event
from app import create_app
from tools.setup_cart_demo import seed

@unittest.skipUnless(os.environ.get('CART_TEST_URL'),'Opt-in Cart PostgreSQL-compatible integration suite.')
class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.schema='cart_test_'+uuid.uuid4().hex
        self.engine=create_engine(os.environ['CART_TEST_URL'],pool_size=1,max_overflow=0,isolation_level='SERIALIZABLE')
        with self.engine.begin() as c: c.execute(text('CREATE SCHEMA '+self.schema))
        @event.listens_for(self.engine,'checkout')
        def set_schema(dbapi,record,proxy):
            with dbapi.cursor() as c: c.execute('SET search_path TO '+self.schema)
        seed(self.engine)
        self.app=create_app();self.app.db.engine.dispose();self.app.db.engine=self.engine
        self.app.config.update(TESTING=True,SECRET_KEY='cart-test-only')
        self.client=self.app.test_client()
    def tearDown(self):
        with self.engine.begin() as c: c.execute(text('DROP SCHEMA '+self.schema+' CASCADE'))
        self.engine.dispose()
    def login(self,uid=1):
        with self.client.session_transaction() as s: s['_user_id']=str(uid);s['_fresh']=True
    def token(self):
        r=self.client.get('/cart');self.assertEqual(r.status_code,200)
        return re.search(rb'name="csrf_token"[^>]*value="([^"]+)"',r.data).group(1).decode()
    def sql(self,q,**args):
        with self.engine.begin() as c:
            r=c.execute(text(q),args)
            return r.fetchall() if r.returns_rows else None
    def snapshot(self):
        return [self.sql(q) for q in ['SELECT id,balance FROM Users ORDER BY id','SELECT * FROM Inventory ORDER BY seller_id,product_id','SELECT * FROM CartItems ORDER BY buyer_id,product_id','SELECT * FROM Orders','SELECT * FROM OrderItems']]
    def checkout(self,token,total='72',address='316 Demo Lane'):
        return self.client.post('/checkout',data=dict(csrf_token=token,total=total,shipping_address=address),follow_redirects=True)
    def test_multi_seller_checkout_and_price_address_snapshots(self):
        self.login();t=self.token();r=self.checkout(t)
        self.assertIn(b'Order placed!',r.data)
        self.assertEqual(self.sql('SELECT balance FROM Users WHERE id=1')[0][0],Decimal('428'))
        self.assertEqual(self.sql('SELECT balance FROM Users WHERE id IN (2,3) ORDER BY id'),[(Decimal('48'),),(Decimal('24'),)])
        self.assertFalse(self.sql('SELECT * FROM CartItems WHERE buyer_id=1'))
        self.assertEqual(self.sql('SELECT quantity FROM Inventory WHERE seller_id=2 AND product_id=1')[0][0],10)
        self.sql("UPDATE Products SET price=99,name='Renamed' WHERE id=1")
        self.sql("UPDATE Users SET address='Changed' WHERE id=1")
        oid=self.sql('SELECT id FROM Orders')[0][0];page=self.client.get('/orders/'+str(oid))
        for value in (b'Ceramic Everyday Mug',b'$72.00',b'316 Demo Lane'):self.assertIn(value,page.data)
    def test_repeated_checkout_cannot_double_charge(self):
        self.login();t=self.token();self.checkout(t);before=self.snapshot()
        self.assertIn(b'Your cart is empty',self.checkout(t).data);self.assertEqual(before,self.snapshot())
    def test_failed_checkout_rolls_back_all_tables(self):
        self.login();t=self.token()
        for mutation,total,message in [("UPDATE Users SET balance=1 WHERE id=1",'72',b'Insufficient balance'),("UPDATE Users SET balance=500 WHERE id=1; UPDATE Inventory SET quantity=0 WHERE seller_id=3 AND product_id=2",'72',b'insufficient stock'),("UPDATE Inventory SET quantity=8 WHERE seller_id=3 AND product_id=2",'71',b'Prices changed')]:
            self.sql(mutation);before=self.snapshot();self.assertIn(message,self.checkout(t,total).data);self.assertEqual(before,self.snapshot())
    def test_shipping_and_total_validation(self):
        self.login();t=self.token();before=self.snapshot()
        for total,address in [('NaN','A'),('-1','A'),('72',''),('72',' '*5),('72','x'*501)]:
            self.checkout(t,total,address);self.assertEqual(before,self.snapshot())
    def test_cart_add_update_remove_and_unavailable(self):
        self.login();t=self.token()
        def change(q,p=1,s=2,action='update'):
            return self.client.post(f'/cart/items/{p}/{s}',data=dict(csrf_token=t,quantity=q,action=action),follow_redirects=True)
        change('1',action='add');self.assertEqual(self.sql('SELECT quantity FROM CartItems WHERE buyer_id=1 AND product_id=1')[0][0],3)
        change('2');self.assertEqual(self.sql('SELECT quantity FROM CartItems WHERE buyer_id=1 AND product_id=1')[0][0],2)
        for q in ('-1','1.5','9999'):
            before=self.snapshot();change(q);self.assertEqual(before,self.snapshot())
        before=self.snapshot();self.assertIn(b'unavailable',change('1',8).data);self.assertEqual(before,self.snapshot())
        self.assertIn(b'quantity of at least 1',change('0',action='add').data)
        self.assertEqual(before,self.snapshot())
        change('0');self.assertFalse(self.sql('SELECT 1 FROM CartItems WHERE buyer_id=1 AND product_id=1'))
    def test_guest_csrf_logout_identity_and_persistence(self):
        for path in ('/cart','/checkout','/cart/items/1/2'):
            self.assertEqual(self.client.get(path).status_code,302)
        self.assertEqual(self.client.post('/checkout').status_code,302)
        self.login();t=self.token();before=self.snapshot()
        self.client.post('/checkout',data=dict(total='72',shipping_address='A'))
        self.client.post('/cart/items/1/2',data=dict(quantity='3'))
        self.assertEqual(before,self.snapshot())
        self.client.post('/cart/items/3/2',data=dict(csrf_token=t,quantity='1',buyer_id='4'))
        self.assertFalse(self.sql('SELECT 1 FROM CartItems WHERE buyer_id=4'))
        data=self.client.get('/api/cart').get_json();self.client.get('/logout')
        self.assertEqual(self.client.get('/cart').status_code,302)
        self.login();self.assertEqual(data,self.client.get('/api/cart').get_json())
        self.assertEqual(self.client.get('/api/users/4/cart').status_code,403)
        self.assertEqual(self.client.get('/cart').headers['Cache-Control'],'no-store')
    def test_product_disabled_or_listing_deleted_preserves_cart(self):
        self.login();t=self.token();self.sql('DELETE FROM Inventory WHERE seller_id=2 AND product_id=1')
        self.assertIn(b'Unavailable',self.client.get('/cart').data);before=self.snapshot()
        self.checkout(t);self.assertEqual(before,self.snapshot())
        self.sql('UPDATE Products SET available=FALSE WHERE id=2')
        self.assertIn(b'Unavailable',self.client.get('/cart').data)
    def test_search_quotes_and_post_login_redirect(self):
        self.login();r=self.client.get('/cart',query_string=dict(q="' OR 1=1 --"));self.assertEqual(r.status_code,200)
        self.assertIn(b'No available listings',r.data)
        self.assertEqual(self.client.get('/cart/items/1/2').location,'/cart')
        self.assertEqual(len(self.sql('SELECT id FROM Users')),4)

    def test_product_offer_to_checkout_and_history(self):
        self.login()
        self.sql('DELETE FROM CartItems WHERE buyer_id=1')
        shop = self.client.get('/').data
        self.assertIn(b'action="/cart/items/4/2"', shop)
        self.assertNotIn(b'action="/cart/items/1/', shop)
        self.assertIn(b'Choose seller', shop)
        product = self.client.get('/products/1').data
        token = re.search(rb'name="csrf_token"[^>]*value="([^"]+)"', product).group(1).decode()
        for path, quantity, source in [('/cart/items/4/2', '1', shop),
                                       ('/cart/items/1/2', '1', product),
                                       ('/cart/items/1/3', '2', product)]:
            self.assertIn(f'action="{path}"'.encode(), source)
            added = self.client.post(path, data=dict(csrf_token=token, quantity=quantity, action='add'))
            self.assertEqual(added.location, '/cart')
        self.assertEqual(self.client.get('/api/cart').get_json()['total'], '66.00')
        placed = self.checkout(token, total='66.00')
        self.assertEqual(placed.status_code, 200)
        self.assertIn(b'Order placed', placed.data)
        self.assertEqual(self.client.get('/api/cart').get_json()['items'], [])
        self.assertIn(b'66.00', self.client.get('/account/purchases').data)

        order_id = self.sql('SELECT id FROM Orders')[0][0]
        self.assertEqual(self.sql('SELECT balance FROM Users WHERE id IN (2,3) ORDER BY id'),
                         [(Decimal('30'),), (Decimal('36'),)])
        for seller, remaining, revenue, lines in [(2, 11, '30.00', [(1, 1), (4, 1)]),
                                                    (3, 6, '36.00', [(1, 2)])]:
            self.login(seller)
            overview = self.client.get('/api/seller/overview').get_json()
            self.assertEqual(overview['sales']['revenue'], revenue)
            orders = self.client.get('/api/seller/orders').get_json()
            self.assertEqual([order['id'] for order in orders['items']], [order_id])
            order = self.client.get(f'/api/seller/orders/{order_id}').get_json()
            self.assertEqual(sorted((item['product_id'], item['quantity']) for item in order['items']), lines)
            inventory = self.client.get('/api/seller/inventory').get_json()
            self.assertEqual(next(item['quantity'] for item in inventory['items'] if item['product_id'] == 1), remaining)
        self.login(4)
        self.assertEqual(self.client.get(f'/api/seller/orders/{order_id}').status_code, 404)
