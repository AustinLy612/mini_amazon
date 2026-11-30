from decimal import Decimal, InvalidOperation
from flask import Blueprint, jsonify, render_template, request, redirect, url_for, flash, abort
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from .models.cart import Cart, CartError

bp=Blueprint('carts',__name__)

@bp.route('/cart')
@login_required
def cart():
    items=Cart.get_items(current_user.id)
    return render_template('cart.html',items=items,total=Cart.total(items),form=FlaskForm(),
                           blocked=any(not x['available'] or x['quantity']>x['stock'] for x in items),
                           account=Cart.account(current_user.id),
                           listings=Cart.listings(request.args.get('q','').strip()[:100]),
                           query=request.args.get('q','').strip()[:100])

@bp.route('/api/cart')
@login_required
def cart_json():
    items=Cart.get_items(current_user.id)
    return jsonify(items=[dict(x,unit_price=format(x['unit_price'],'.2f'),subtotal=format(x['subtotal'],'.2f')) for x in items],total=format(Cart.total(items),'.2f'))

@bp.route('/cart/items/<int:product>/<int:seller>',methods=['GET','POST'])
@login_required
def change(product,seller):
    if request.method == 'GET':
        return redirect(url_for('carts.cart'))
    form=FlaskForm()
    if not form.validate_on_submit():
        flash('The form expired. Reload the page and try again.','error')
        return redirect(url_for('carts.cart'),303)
    try:
        raw=request.form.get('quantity','')
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 3:
            raise CartError('Enter a whole-number quantity.')
        Cart.change(current_user.id,product,seller,int(raw),request.form.get('action')=='add')
        flash('Item removed.' if int(raw)==0 else 'Your cart has been updated.','success')
    except CartError as e:
        flash(str(e),'error')
    return redirect(url_for('carts.cart'),303)

@bp.route('/checkout',methods=['GET','POST'])
@login_required
def checkout():
    if request.method=='GET':
        return redirect(url_for('carts.cart'))
    if not FlaskForm().validate_on_submit():
        flash('The form expired. Reload the page and try again.','error')
        return redirect(url_for('carts.cart'),303)
    try:
        total=Decimal(request.form.get('total',''))
        if not total.is_finite() or total<0:
            raise InvalidOperation
        oid=Cart.checkout(current_user.id,total,request.form.get('shipping_address'))
    except (InvalidOperation,CartError) as e:
        flash(str(e) if isinstance(e,CartError) else 'Invalid checkout total. Reload your cart.','error')
        return redirect(url_for('carts.cart'),303)
    flash('Order placed! Your payment is complete.','success')
    return redirect(url_for('carts.confirmation',order_id=oid),303)


@bp.after_request
def private_cart_cache(response):
    response.headers['Cache-Control'] = 'no-store'
    return response


@bp.route('/cart/orders/<int:order_id>')
@login_required
def confirmation(order_id):
    from .models.order import Order
    order = Order.detail(current_user.id, order_id)
    if order is None:
        abort(404)
    return render_template('carts/confirmation.html', order=order)
