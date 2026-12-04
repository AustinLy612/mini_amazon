from decimal import Decimal
from flask import current_app as app
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

class CartError(ValueError):
    pass


def cart_write(function):
    from functools import wraps
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except DBAPIError as error:
            if getattr(error.orig, 'pgcode', None) in ('40001', '40P01'):
                raise CartError('Inventory changed while saving. Reload your cart and try again.') from error
            raise
    return wrapped

class Cart:
    @staticmethod
    def get_items(buyer_id):
        rows = app.db.execute('''SELECT c.product_id,c.seller_id,p.name,
          u.firstname || ' ' || u.lastname,c.quantity,p.price,COALESCE(i.quantity,0),
          (COALESCE(i.quantity,0)>0 AND p.available)
          FROM CartItems c JOIN Products p ON p.id=c.product_id
          JOIN Users u ON u.id=c.seller_id
          LEFT JOIN Inventory i ON i.seller_id=c.seller_id AND i.product_id=c.product_id
          WHERE c.buyer_id=:buyer_id ORDER BY c.product_id,c.seller_id''', buyer_id=buyer_id)
        return [dict(product_id=r[0],seller_id=r[1],name=r[2],seller_name=r[3],quantity=r[4],
                     unit_price=Decimal(str(r[5])),subtotal=Decimal(str(r[5]))*r[4],stock=r[6],available=bool(r[7])) for r in rows]

    @staticmethod
    def total(items):
        return sum((i['subtotal'] for i in items), Decimal('0.00'))

    @staticmethod
    @cart_write
    def change(buyer, product, seller, quantity, add=False):
        if not isinstance(quantity,int) or not 0 <= quantity <= 999:
            raise CartError('Quantity must be a whole number between 0 and 999.')
        if add and quantity == 0:
            raise CartError('Enter a quantity of at least 1 to add an item.')
        with app.db.engine.begin() as c:
            c.execute(text('SELECT id FROM Users WHERE id=:b FOR UPDATE'),dict(b=buyer))
            args=dict(b=buyer,p=product,s=seller,q=quantity)
            if quantity == 0:
                c.execute(text('DELETE FROM CartItems WHERE buyer_id=:b AND product_id=:p AND seller_id=:s'),args)
                return
            listing=c.execute(text('''SELECT i.quantity,p.available FROM Inventory i JOIN Products p ON p.id=i.product_id
              WHERE i.product_id=:p AND i.seller_id=:s FOR UPDATE OF i,p'''),args).first()
            old=c.execute(text('SELECT quantity FROM CartItems WHERE buyer_id=:b AND product_id=:p AND seller_id=:s'),args).scalar()
            quantity += (old or 0) if add else 0
            if seller == int(buyer):
                raise CartError('You cannot purchase your own listing.')
            if not listing or not listing[1] or listing[0] <= 0:
                raise CartError('This product is unavailable. Please choose another listing.')
            if quantity > min(listing[0],999):
                raise CartError(f'Only {min(listing[0],999)} units can be added to this cart.')
            args['q']=quantity
            c.execute(text('''INSERT INTO CartItems(buyer_id,product_id,seller_id,quantity) VALUES(:b,:p,:s,:q)
              ON CONFLICT(buyer_id,product_id,seller_id) DO UPDATE SET quantity=EXCLUDED.quantity'''),args)

    @staticmethod
    def checkout(buyer, expected_total, shipping_address=None):
        """One SERIALIZABLE transaction: lock accounts, validate, pay, snapshot, clear."""
        try:
            with app.db.engine.begin() as c:
                # A stable account lock order avoids buyer/seller lock inversion.
                accounts=c.execute(text('''SELECT id,balance,firstname,lastname,address FROM Users
                  WHERE id=:b OR id IN (SELECT seller_id FROM CartItems WHERE buyer_id=:b)
                  ORDER BY id FOR UPDATE'''),dict(b=buyer)).mappings().all()
                account=next(x for x in accounts if x['id']==int(buyer))
                lines=c.execute(text('''SELECT c.product_id,c.seller_id,c.quantity,p.name,p.price,p.available
                  FROM CartItems c JOIN Products p ON p.id=c.product_id WHERE c.buyer_id=:b
                  ORDER BY c.seller_id,c.product_id FOR UPDATE OF c,p'''),dict(b=buyer)).mappings().all()
                if not lines:
                    raise CartError('Your cart is empty. No payment was taken.')
                address = shipping_address if shipping_address is not None else account['address']
                if not isinstance(address, str) or not 1 <= len(address.strip()) <= 500:
                    raise CartError('Enter a shipping address of 1–500 characters before checkout.')
                address = address.strip()
                total=sum((x['price']*x['quantity'] for x in lines),Decimal('0'))
                if total != expected_total:
                    raise CartError('Prices changed. Review the updated total before trying again.')
                if account['balance'] < total:
                    raise CartError('Insufficient balance. Your cart and balance have not changed.')
                for x in lines:
                    stock=c.execute(text('''SELECT quantity FROM Inventory WHERE seller_id=:s AND product_id=:p FOR UPDATE'''),dict(s=x['seller_id'],p=x['product_id'])).scalar()
                    if x['seller_id']==int(buyer) or not x['available'] or stock is None or stock<x['quantity']:
                        raise CartError(f"{x['name']} is unavailable or has insufficient stock. No payment was taken.")
                oid=c.execute(text('''INSERT INTO Orders(buyer_id,buyer_name_snapshot,shipping_address_snapshot)
                  VALUES(:b,:name,:address) RETURNING id'''),dict(b=buyer,name=account['firstname']+' '+account['lastname'],address=address)).scalar_one()
                c.execute(text('UPDATE Users SET balance=balance-:amount WHERE id=:b'),dict(amount=total,b=buyer))
                for x in lines:
                    a=dict(o=oid,s=x['seller_id'],p=x['product_id'],n=x['name'],q=x['quantity'],price=x['price'],amount=x['price']*x['quantity'])
                    c.execute(text('''INSERT INTO OrderItems(order_id,seller_id,product_id,product_name_snapshot,quantity,unit_price)
                      VALUES(:o,:s,:p,:n,:q,:price)'''),a)
                    c.execute(text('UPDATE Inventory SET quantity=quantity-:q WHERE seller_id=:s AND product_id=:p'),a)
                    c.execute(text('UPDATE Users SET balance=balance+:amount WHERE id=:s'),a)
                c.execute(text('DELETE FROM CartItems WHERE buyer_id=:b'),dict(b=buyer))
                return oid
        except DBAPIError as e:
            if getattr(e.orig,'pgcode',None) in ('40001','40P01'):
                raise CartError('Your cart or inventory changed during checkout. Please review and try again.') from e
            raise

    @staticmethod
    def account(buyer):
        row = app.db.execute('SELECT balance, address FROM Users WHERE id=:buyer', buyer=buyer)[0]
        return dict(balance=Decimal(str(row[0])), address=row[1] or '')

    @staticmethod
    def listings(query=''):
        return app.db.execute("""SELECT p.id AS product_id,i.seller_id,p.name,
          u.firstname || ' ' || u.lastname AS seller_name,p.price,i.quantity
          FROM Inventory i JOIN Products p ON p.id=i.product_id JOIN Users u ON u.id=i.seller_id
          WHERE p.available AND i.quantity>0 AND LOWER(p.name) LIKE LOWER(:query)
          ORDER BY p.name,i.seller_id LIMIT 40""",query='%'+query+'%')
