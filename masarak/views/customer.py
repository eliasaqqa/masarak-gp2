from datetime import date, datetime, timedelta
from decimal import Decimal

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

from .. import login_required
from ..models import Interaction, MenuItem, Order, Payment, PaymentMethod, Place, Product, Provider, db
from ..services import catalog
from ..services.commerce import (PaymentError, add_food, cancel_order, cart_totals, confirm_3ds, get_cart, place_order,
                                 set_cart, start_payment, sync_status, wallet_apply)

bp = Blueprint("customer", __name__)


@bp.route("/")
@login_required
def home():
    u = g.user
    if u.role == "admin":
        return redirect(url_for("admin.dashboard"))
    orders = Order.query.filter_by(user_id=u.id).order_by(Order.created_at.desc()).limit(10).all()
    active = [o for o in orders if sync_status(o)["active"]]
    db.session.commit()
    basket = session.get("basket") or catalog.DEFAULT_BASKET
    hour = datetime.now().hour
    return render_template("customer/home.html", home=catalog.home_of(u), places=Place.query.all(),
                           recs=catalog.recommended_restaurants(u), hotels=catalog.hotels(u)[:2], active=active[:2],
                           basket=catalog.compare_basket(basket),
                           greeting="Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening")


@bp.route("/location", methods=["POST"])
@login_required
def set_location():
    p = Place.query.filter_by(code=request.form.get("place")).first_or_404()
    g.user.prefs.home = p
    db.session.commit()
    return redirect(request.referrer or url_for("customer.home"))


# ------------------------------------------------------------------ food
@bp.route("/food")
@login_required
def food():
    dish = request.args.get("dish", "kabsa")
    sort = request.args.get("sort", "value")
    offers = catalog.dish_offers(g.user, dish, sort)
    best = max(offers, key=lambda o: o["score"]) if offers else None
    return render_template("customer/food.html", dishes=catalog.dishes(), dish=dish, sort=sort, offers=offers, best=best,
                           restaurants=Provider.query.filter_by(category="restaurant", is_visible=True).all(),
                           dish_name=catalog.DISH_NAMES.get(dish, (dish,))[0])


@bp.route("/restaurant/<int:rid>")
@login_required
def restaurant(rid):
    r = Provider.query.filter_by(id=rid, category="restaurant").first_or_404()
    db.session.add(Interaction(user_id=g.user.id, provider_id=r.id, event="view"))
    db.session.commit()
    cart = get_cart()
    qty = {i["id"]: i["qty"] for i in cart["items"]} if cart and cart.get("provider_id") == r.id else {}
    home = catalog.home_of(g.user)
    dist = catalog.km_between(home.lat, home.lng, r.lat, r.lng)
    cats = list(dict.fromkeys(m.category for m in r.menu))
    return render_template("customer/restaurant.html", r=r, cats=cats, qty=qty, dist=dist, eta=round(r.prep_minutes + dist * 3),
                           cart=cart if qty else None, totals=cart_totals(cart) if qty else None,
                           conflict=cart if cart and cart.get("provider_id") != r.id else None)


@bp.route("/cart/food", methods=["POST"])
@login_required
def cart_food():
    r = Provider.query.get_or_404(int(request.form["restaurant"]))
    item = MenuItem.query.filter_by(id=int(request.form["item"]), restaurant_id=r.id).first_or_404()
    cart, conflict = add_food(r, item, int(request.form.get("delta", 1)), replace=request.form.get("replace") == "1")
    if conflict:
        flash(f"Your cart has items from {conflict['provider']}. Press “Start new cart” to replace them.", "error")
    elif int(request.form.get("delta", 1)) > 0:
        db.session.add(Interaction(user_id=g.user.id, provider_id=r.id, event="add_to_cart"))
        db.session.commit()
    return redirect(url_for("customer.restaurant", rid=r.id) + f"#item-{item.id}")


# ------------------------------------------------------------------ grocery
@bp.route("/grocery", methods=["GET", "POST"])
@login_required
def grocery():
    basket = dict(session.get("basket") or catalog.DEFAULT_BASKET)
    if request.method == "POST":
        code, action = request.form.get("product"), request.form.get("action")
        if action == "add":
            basket[code] = basket.get(code, 0) + 1
        elif action == "remove":
            basket[code] = max(0, basket.get(code, 0) - 1)
            if not basket[code]:
                basket.pop(code)
        elif action == "order":
            cmp = catalog.compare_basket(basket)
            sel = next((s for s in cmp["stores"] if s["store"].id == int(request.form["store"])), None)
            if not sel or sel["below_min"] or sel["missing"]:
                flash("This store cannot take this basket. Choose another store.", "error")
            else:
                set_cart({"service": "grocery", "provider_id": sel["store"].id, "provider": sel["store"].name,
                          "items": [{"id": l["product"].id, "name": l["product"].name, "price": str(l["price"]), "qty": l["qty"]} for l in sel["lines"]]})
                return redirect(url_for("customer.checkout"))
        session["basket"] = basket
        return redirect(url_for("customer.grocery", store=request.form.get("store")))
    cmp = catalog.compare_basket(basket)
    chosen = request.args.get("store", type=int) or (cmp["stores"][0]["store"].id if cmp["stores"] else None)
    return render_template("customer/grocery.html", basket=basket, cmp=cmp, chosen=chosen,
                           selected=next((s for s in cmp["stores"] if s["store"].id == chosen), None),
                           products=Product.query.order_by(Product.name).all())


# ------------------------------------------------------------------ hotels
@bp.route("/hotels", methods=["GET", "POST"])
@login_required
def hotels():
    a = request.values
    check_in = a.get("check_in") or (date.today() + timedelta(days=1)).isoformat()
    check_out = a.get("check_out") or (date.today() + timedelta(days=3)).isoformat()
    try:
        nights = (date.fromisoformat(check_out) - date.fromisoformat(check_in)).days
    except ValueError:
        nights = 0
    if request.method == "POST":
        h = Provider.query.filter_by(id=int(a["hotel"]), category="hotel").first_or_404()
        if nights < 1 or date.fromisoformat(check_in) < date.today():
            flash("Choose a check-in from today and a check-out after it.", "error")
        else:
            set_cart({"service": "hotel", "provider_id": h.id, "provider": h.name,
                      "items": [{"id": h.id, "name": f"{h.name} · {nights} nights", "price": str(h.price_night), "qty": nights}],
                      "meta": {"check_in": check_in, "check_out": check_out, "nights": nights, "guests": int(a.get("guests", 2))}})
            return redirect(url_for("customer.checkout"))
    near = a.get("near") or catalog.home_of(g.user).code
    max_price = int(a.get("max_price", 800))
    sort = a.get("sort", "match")
    rows = catalog.hotels(g.user, near, max_price, sort) if nights > 0 else []
    best = max(rows, key=lambda r: r["score"]) if rows else None
    return render_template("customer/hotels.html", rows=rows, best=best, places=Place.query.all(), near=near, max_price=max_price,
                           sort=sort, check_in=check_in, check_out=check_out, nights=nights, guests=int(a.get("guests", 2)),
                           today=date.today().isoformat())


# ------------------------------------------------------------------ rides
@bp.route("/ride", methods=["GET", "POST"])
@login_required
def ride():
    a = request.values
    frm, to = a.get("from", "ayu"), a.get("to", "kkia")
    when = a.get("when") or ""
    at = datetime.fromisoformat(when) if when else None
    error, quotes, pa, pb = None, [], None, None
    try:
        quotes, pa, pb = catalog.ride_quotes(frm, to, at)
    except ValueError as e:
        error = str(e)
    pick = a.get("pick", type=int) or (quotes[0]["provider"].id if quotes else None)
    if request.method == "POST" and quotes:
        q = next(q for q in quotes if q["provider"].id == pick)
        set_cart({"service": "ride", "provider_id": q["provider"].id, "provider": q["provider"].name,
                  "items": [{"id": q["provider"].id, "name": f"{q['provider'].name} · {q['provider'].vehicle_class}", "price": str(q["price"]), "qty": 1}],
                  "meta": {"from": frm, "to": to, "km": q["km"], "minutes": q["minutes"], "scheduled": when or None}})
        return redirect(url_for("customer.checkout"))
    best = max(quotes, key=lambda q: q["score"]) if quotes else None
    return render_template("customer/ride.html", places=Place.query.all(), frm=frm, to=to, when=when, quotes=quotes, pick=pick,
                           best=best, error=error, a=pa, b=pb)


# ------------------------------------------------------------------ checkout + 3-D Secure
@bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    cart = get_cart()
    if request.method == "POST" and request.form.get("action") == "clear":
        set_cart(None)
        return redirect(url_for("customer.home"))
    if not cart:
        return render_template("customer/checkout.html", cart=None)
    totals = cart_totals(cart)
    cards = PaymentMethod.query.filter_by(user_id=g.user.id).all()
    if request.method == "POST":
        method = request.form.get("method", "")
        snapshot = dict(cart, address=request.form.get("address"), note=request.form.get("note", "")[:255])
        try:
            p = start_payment(g.user, method, totals["total"], "order", cart=snapshot)
            db.session.commit()
        except PaymentError as e:
            db.session.rollback()
            flash(str(e), "error")
            return redirect(url_for("customer.checkout"))
        if p.status == "requires_3ds":
            return redirect(url_for("customer.three_ds", ref=p.reference))
        return _finish_order(p)
    provider = db.session.get(Provider, cart["provider_id"])
    return render_template("customer/checkout.html", cart=cart, totals=totals, cards=cards, provider=provider, places=Place.query.all(),
                           home=catalog.home_of(g.user), wallet=g.user.wallet,
                           a=Place.query.filter_by(code=(cart.get("meta") or {}).get("from")).first(),
                           b=Place.query.filter_by(code=(cart.get("meta") or {}).get("to")).first())


def _finish_order(payment):
    snap = payment.pending_cart
    try:
        addr = Place.query.filter_by(code=snap.get("address")).first() if snap.get("address") else None
        order = place_order(g.user, payment, snap, addr.id if addr else None, snap.get("note"))
        db.session.add(Interaction(user_id=g.user.id, provider_id=order.provider_id, event="order"))
        db.session.commit()
    except PaymentError as e:
        db.session.rollback()
        flash(str(e), "error")
        return redirect(url_for("customer.checkout"))
    set_cart(None)
    flash(f"Payment approved. Order {order.number} placed.", "ok")
    return redirect(url_for("customer.order", number=order.number))


@bp.route("/pay/<ref>", methods=["GET", "POST"])
@login_required
def three_ds(ref):
    p = Payment.query.filter_by(reference=ref, user_id=g.user.id).first_or_404()
    error = None
    if request.method == "POST":
        try:
            confirm_3ds(p, request.form.get("otp", ""))
            db.session.commit()
        except PaymentError as e:
            error = str(e)
        else:
            if p.purpose == "order":
                return _finish_order(p)
            wallet_apply(g.user.id, p.amount, "topup", f"Wallet top-up · {p.method_label}", p.id)
            db.session.commit()
            flash(f"SAR {p.amount:.2f} added to your wallet.", "ok")
            return redirect(url_for("customer.wallet"))
    return render_template("customer/three_ds.html", p=p, error=error)


# ------------------------------------------------------------------ orders + tracking
@bp.route("/orders")
@login_required
def orders():
    rows = Order.query.filter_by(user_id=g.user.id).order_by(Order.created_at.desc()).limit(60).all()
    prog = {o.id: sync_status(o) for o in rows}
    db.session.commit()
    tab = request.args.get("tab", "active")
    return render_template("customer/orders.html", rows=[o for o in rows if prog[o.id]["active"] == (tab == "active")], prog=prog,
                           tab=tab, n_active=sum(1 for o in rows if prog[o.id]["active"]))


@bp.route("/orders/<number>")
@login_required
def order(number):
    o = Order.query.filter_by(number=number, user_id=g.user.id).first_or_404()
    p = sync_status(o)
    db.session.commit()
    pa = pb = None
    if o.service == "ride":
        pa, pb = Place.query.filter_by(code=o.meta["from"]).first(), Place.query.filter_by(code=o.meta["to"]).first()
    elif o.service == "food":
        pa, pb = o.provider, o.address or catalog.home_of(g.user)
    elif o.service == "grocery":
        home = o.address or catalog.home_of(g.user)
        pa = {"lat": float(home.lat) + 0.03, "lng": float(home.lng) - 0.02}
        pb = home
    point = lambda x: {"lat": float(x["lat"] if isinstance(x, dict) else x.lat), "lng": float(x["lng"] if isinstance(x, dict) else x.lng)} if x else None  # noqa: E731
    return render_template("customer/order.html", o=o, p=p, a=point(pa), b=point(pb))


@bp.route("/orders/<number>/cancel", methods=["POST"])
@login_required
def cancel(number):
    o = Order.query.filter_by(number=number, user_id=g.user.id).first_or_404()
    try:
        cancel_order(g.user, o)
        db.session.commit()
        flash(f"Cancelled. SAR {o.total:.2f} refunded to your wallet.", "ok")
    except PaymentError as e:
        db.session.rollback()
        flash(str(e), "error")
    return redirect(url_for("customer.order", number=number))


# ------------------------------------------------------------------ wallet
@bp.route("/wallet", methods=["GET", "POST"])
@login_required
def wallet():
    cards = PaymentMethod.query.filter_by(user_id=g.user.id).all()
    if request.method == "POST":
        try:
            amount = Decimal(request.form.get("amount", "0"))
        except ArithmeticError:
            amount = Decimal(0)
        if not (Decimal(10) <= amount <= Decimal(5000)):
            flash("Enter an amount between SAR 10 and SAR 5,000.", "error")
            return redirect(url_for("customer.wallet"))
        try:
            p = start_payment(g.user, request.form.get("method", ""), amount, "wallet_topup")
            db.session.commit()
        except PaymentError as e:
            flash(str(e), "error")
            return redirect(url_for("customer.wallet"))
        return redirect(url_for("customer.three_ds", ref=p.reference))
    return render_template("customer/wallet.html", w=g.user.wallet, cards=cards)


# ------------------------------------------------------------------ assistant + profile
@bp.route("/assistant")
@login_required
def assistant():
    from ..models import ChatMessage
    msgs = ChatMessage.query.filter_by(user_id=g.user.id).order_by(ChatMessage.created_at).limit(40).all()
    return render_template("customer/assistant.html", msgs=msgs)


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    u = g.user
    if request.method == "POST":
        f = request.form
        name, phone = f.get("name", "").strip(), f.get("phone", "").replace(" ", "")
        if len(name) < 2:
            flash("Enter your full name.", "error")
        else:
            u.full_name, u.phone = name, phone or u.phone
            u.prefs.cuisines = f.getlist("cuisines")
            u.prefs.budget = f.get("budget", "mid")
            u.prefs.home = Place.query.filter_by(code=f.get("home")).first() or u.prefs.home
            u.prefs.personalised = bool(f.get("personalised"))
            u.prefs.notifications = bool(f.get("notifications"))
            db.session.commit()
            flash("Saved", "ok")
        return redirect(url_for("customer.profile"))
    return render_template("customer/profile.html", u=u, places=Place.query.all(),
                           cuisines=[("saudi", "Saudi"), ("grill", "Grills"), ("rice", "Rice dishes"), ("burger", "Burgers"),
                                     ("shawarma", "Shawarma"), ("fast", "Fast food"), ("budget", "Budget")])


_ = abort
