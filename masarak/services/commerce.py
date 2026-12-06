"""Cart, payments (sandbox 3-D Secure), orders, wallet and refunds."""
import random
import secrets
from decimal import Decimal

from flask import current_app, session

from ..models import (AuditLog, Order, OrderItem, OrderStatus, Payment, PaymentMethod, Provider, TIMELINES, Wallet,
                      WalletTxn, db, now)

D = lambda x: Decimal(str(x)).quantize(Decimal("0.01"))  # noqa: E731


class PaymentError(Exception):
    pass


# ------------------------------------------------------------------ cart (Flask session)
def get_cart():
    return session.get("cart")


def set_cart(cart):
    if not cart or not cart.get("items"):
        session.pop("cart", None)
        return None
    session["cart"] = cart
    session.modified = True
    return cart


def cart_totals(cart):
    if not cart or not cart.get("items"):
        return {"subtotal": D(0), "delivery": D(0), "service": D(0), "total": D(0), "count": 0}
    subtotal = sum(D(i["price"]) * i["qty"] for i in cart["items"])
    delivery = service = D(0)
    if cart["service"] in ("food", "grocery"):
        delivery = D(Provider.query.get(cart["provider_id"]).delivery_fee)
        service = D(2)
    return {"subtotal": D(subtotal), "delivery": delivery, "service": service, "total": D(subtotal + delivery + service),
            "count": sum(i["qty"] for i in cart["items"])}


def add_food(restaurant, item, delta, replace=False):
    cart = get_cart()
    if cart and (cart["service"] != "food" or cart["provider_id"] != restaurant.id):
        if not replace:
            return None, cart
        cart = None
    cart = cart or {"service": "food", "provider_id": restaurant.id, "provider": restaurant.name, "items": []}
    line = next((i for i in cart["items"] if i["id"] == item.id), None)
    if line:
        line["qty"] += delta
    elif delta > 0:
        cart["items"].append({"id": item.id, "name": item.name, "price": str(item.price), "qty": delta})
    cart["items"] = [i for i in cart["items"] if i["qty"] > 0]
    return set_cart(cart), None


# ------------------------------------------------------------------ wallet ledger
def wallet_apply(user_id, amount, kind, description, payment_id=None):
    """Credit (+) or debit (−) the wallet with a row lock; never below zero."""
    w = Wallet.query.filter_by(user_id=user_id).with_for_update().first()
    if w is None:
        w = Wallet(user_id=user_id, balance=D(0))
        db.session.add(w)
        db.session.flush()
    new_balance = D(w.balance) + D(amount)
    if new_balance < 0:
        raise PaymentError(f"Your wallet balance (SAR {w.balance}) is too low for this payment.")
    w.balance = new_balance
    db.session.add(WalletTxn(user_id=user_id, type=kind, amount=D(amount), balance_after=new_balance,
                             description=description, payment_id=payment_id))
    return new_balance


# ------------------------------------------------------------------ payments
def start_payment(user, method_key, amount, purpose, cart=None):
    """method_key: card id ('card:12'), 'apple_pay' or 'wallet'. Cards need 3-D Secure."""
    if method_key == "wallet":
        method, label, three_ds = "wallet", "Masarak wallet", False
        if D(user.wallet.balance) < D(amount):
            raise PaymentError("Your wallet balance is too low for this payment. Top up or choose a card.")
    elif method_key == "apple_pay":
        method, label, three_ds = "apple_pay", "Apple Pay", False
    else:
        card = PaymentMethod.query.filter_by(id=int(method_key.split(":")[1]), user_id=user.id).first()
        if not card:
            raise PaymentError("Choose a payment method.")
        method, label, three_ds = card.type, card.label, True
    p = Payment(reference="pay_" + secrets.token_hex(8), user_id=user.id, purpose=purpose, method=method, method_label=label,
                amount=D(amount), status="requires_3ds" if three_ds else "approved", three_ds=three_ds, pending_cart=cart,
                gateway_txn_id=None if three_ds else "txn_sbx_" + secrets.token_hex(5))
    db.session.add(p)
    db.session.flush()
    return p


def confirm_3ds(payment, otp):
    if payment.status != "requires_3ds":
        raise PaymentError("This payment is no longer waiting for verification.")
    if str(otp).strip() != current_app.config["SANDBOX_BANK_OTP"]:
        raise PaymentError("Your bank rejected the code. Check the one-time password and try again.")
    payment.status = "approved"
    payment.gateway_txn_id = "txn_sbx_" + secrets.token_hex(5)
    return payment


# ------------------------------------------------------------------ orders
def _next_number():
    last = db.session.query(db.func.max(Order.id)).scalar() or 0
    return f"MS-{20400 + last + 1}"


def place_order(user, payment, cart, address_place_id=None, address_note=None):
    totals = cart_totals(cart)
    if D(payment.amount) != totals["total"]:
        raise PaymentError("The amount changed. Review your order and pay again.")
    first_status = TIMELINES[cart["service"]][0][0]
    order = Order(number=_next_number(), user_id=user.id, provider_id=cart["provider_id"], service=cart["service"], status=first_status,
                  subtotal=totals["subtotal"], delivery_fee=totals["delivery"], service_fee=totals["service"], total=totals["total"],
                  address_place_id=address_place_id, address_note=address_note, meta=cart.get("meta") or {})
    if order.service == "ride":
        order.meta = dict(order.meta, driver={"name": "Abdullah K.", "car": "Toyota Camry · White",
                                              "plate": f"ABC {random.randint(1000, 9999)}", "rating": 4.8})
    for i in cart["items"]:
        order.items.append(OrderItem(description=i["name"], quantity=i["qty"], unit_price=D(i["price"])))
    order.history.append(OrderStatus(status=first_status))
    db.session.add(order)
    db.session.flush()
    payment.order_id = order.id
    payment.pending_cart = None
    if payment.method == "wallet":
        wallet_apply(user.id, -order.total, "payment", cart["provider"], payment.id)
    return order


def sync_status(order):
    """Write timeline steps reached since the last visit into order_status_history."""
    p = order.progress()
    if p["step"] >= 0 and p["status"] != order.status:
        order.status = p["status"]
        order.history.append(OrderStatus(status=p["status"]))
    return p


def cancel_order(user, order):
    p = sync_status(order)
    if not p["active"]:
        raise PaymentError("This order is already finished.")
    if order.service in ("food", "grocery") and p["step"] >= 2:
        raise PaymentError("The store is already preparing this order, so it can no longer be cancelled.")
    if order.service == "ride" and p["step"] >= 3:
        raise PaymentError("The trip has started and can no longer be cancelled.")
    _refund(order, "Cancelled by customer", actor=user)
    order.status = "cancelled"
    order.history.append(OrderStatus(status="cancelled"))


def refund_order(admin, order, reason):
    if order.status in ("refunded", "cancelled", "failed"):
        raise PaymentError(f"Order {order.number} cannot be refunded (status: {order.status}).")
    _refund(order, reason, actor=admin)
    order.status = "refunded"
    order.history.append(OrderStatus(status="refunded"))


def _refund(order, reason, actor):
    pay = next((p for p in order.payments if p.status == "approved"), None)
    if not pay:
        raise PaymentError(f"Order {order.number} has no approved payment.")
    pay.status = "refunded"
    wallet_apply(order.user_id, order.total, "refund", f"Refund · {order.number}", pay.id)
    db.session.add(AuditLog(actor_id=actor.id if actor else None, action="order.refund", entity="order",
                            entity_id=order.number, details={"amount": str(order.total), "reason": reason}))


def audit(actor, action, entity, entity_id, **details):
    db.session.add(AuditLog(actor_id=actor.id if actor else None, action=action, entity=entity,
                            entity_id=str(entity_id), details=details or None, created_at=now()))
