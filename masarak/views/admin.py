from datetime import timedelta
from decimal import Decimal

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for

from .. import admin_required
from ..models import (AuditLog, Order, Payment, Product, Provider, RecommendationModel, RecommendationWeights, ScrapedItem,
                      ScrapeRun, ScrapeSource, StorePrice, User, db, now)
from ..scraping.adapters import ADAPTERS
from ..scraping.http import Blocked, FetchError
from ..scraping.service import _store_for, _upsert_price, client, same_site, start_background
from ..services import catalog
from ..services.commerce import PaymentError, audit, refund_order

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/")
@admin_required
def dashboard():
    since = now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=13)
    orders = Order.query.filter(Order.created_at >= since).all()
    prev = Order.query.filter(Order.created_at >= since - timedelta(days=14), Order.created_at < since).count()
    per_day = []
    for i in range(14):
        d0 = since + timedelta(days=i)
        per_day.append({"day": d0, "count": sum(1 for o in orders if d0 <= o.created_at < d0 + timedelta(days=1))})
    by_service = {s: sum(1 for o in orders if o.service == s) for s in ("food", "ride", "grocery", "hotel")}
    pays = Payment.query.filter(Payment.created_at >= since, Payment.purpose == "order").all()
    approved = [p for p in pays if p.status in ("approved", "refunded")]
    runs = ScrapeRun.query.order_by(ScrapeRun.started_at.desc()).limit(5).all()
    return render_template("admin/dashboard.html", n_orders=len(orders), prev=prev, per_day=per_day, by_service=by_service,
                           revenue=sum(p.amount for p in pays if p.status == "approved"),
                           approval=(100 * len(approved) / len(pays)) if pays else 100,
                           customers=len({o.user_id for o in orders}), n_customers=User.query.filter_by(role="customer").count(),
                           latest=Order.query.order_by(Order.created_at.desc()).limit(8).all(), runs=runs,
                           max_day=max([d["count"] for d in per_day] + [1]))


@bp.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    if request.method == "POST":
        u = User.query.get_or_404(int(request.form["user"]))
        if u.id == g.user.id:
            flash("You cannot change your own account here.", "error")
        else:
            if request.form.get("status") in ("active", "suspended"):
                u.status = request.form["status"]
                audit(g.user, f"user.{u.status}", "user", u.email)
            if request.form.get("role") in ("customer", "provider_staff", "admin"):
                u.role = request.form["role"]
                audit(g.user, "user.role", "user", u.email, role=u.role)
            db.session.commit()
            flash("User updated", "ok")
        return redirect(request.referrer or url_for("admin.users"))
    q = request.args.get("q", "").strip()
    role, status = request.args.get("role", ""), request.args.get("status", "")
    query = User.query
    if q:
        like = f"%{q}%"
        query = query.filter((User.full_name.ilike(like)) | (User.email.ilike(like)) | (User.phone.ilike(like)))
    if role:
        query = query.filter_by(role=role)
    if status:
        query = query.filter_by(status=status)
    page = query.order_by(User.created_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=10)
    counts = dict(db.session.query(Order.user_id, db.func.count()).group_by(Order.user_id).all())
    return render_template("admin/users.html", page=page, counts=counts, q=q, role=role, status=status)


@bp.route("/providers", methods=["GET", "POST"])
@admin_required
def providers():
    if request.method == "POST":
        p = Provider.query.get_or_404(int(request.form["provider"]))
        p.is_visible = request.form.get("visible") == "1"
        audit(g.user, "provider.show" if p.is_visible else "provider.hide", "provider", p.code)
        db.session.commit()
        flash(f"{p.name} is now {'visible' if p.is_visible else 'hidden'} in the app.", "ok")
        return redirect(url_for("admin.providers", cat=request.form.get("cat", "")))
    cat = request.args.get("cat", "")
    query = Provider.query.order_by(Provider.category, Provider.name)
    if cat:
        query = query.filter_by(category=cat)
    counts = dict(db.session.query(Provider.category, db.func.count()).group_by(Provider.category).all())
    return render_template("admin/providers.html", rows=query.all(), cat=cat, counts=counts)


@bp.route("/orders", methods=["GET", "POST"])
@admin_required
def orders():
    if request.method == "POST":
        o = Order.query.get_or_404(int(request.form["order"]))
        try:
            refund_order(g.user, o, request.form.get("reason") or "Refunded by support")
            db.session.commit()
            flash(f"Order {o.number} refunded to the customer's wallet.", "ok")
        except PaymentError as e:
            db.session.rollback()
            flash(str(e), "error")
        return redirect(url_for("admin.orders", sel=o.number))
    q, service, pay = request.args.get("q", "").strip(), request.args.get("service", ""), request.args.get("pay", "")
    query = Order.query.join(User)
    if q:
        like = f"%{q}%"
        query = query.filter((Order.number.ilike(like)) | (User.full_name.ilike(like)))
    if service:
        query = query.filter(Order.service == service)
    if pay:
        query = query.filter(Order.payments.any(Payment.status == pay))
    page = query.order_by(Order.created_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=12)
    sel = Order.query.filter_by(number=request.args.get("sel")).first() if request.args.get("sel") else (page.items[0] if page.items else None)
    return render_template("admin/orders.html", page=page, sel=sel, q=q, service=service, pay=pay)


# ------------------------------------------------------------------ web scraping
@bp.route("/scraping")
@admin_required
def scraping():
    sources = ScrapeSource.query.order_by(ScrapeSource.id).all()
    runs = ScrapeRun.query.order_by(ScrapeRun.started_at.desc()).limit(15).all()
    kind = request.args.get("kind", "")
    items_q = ScrapedItem.query.order_by(ScrapedItem.scraped_at.desc())
    if kind:
        items_q = items_q.filter_by(kind=kind)
    pending = ScrapedItem.query.filter_by(match_status="pending").order_by(ScrapedItem.match_score.desc()).limit(10).all()
    return render_template("admin/scraping.html", sources=sources, runs=runs, items=items_q.limit(50).all(), pending=pending, kind=kind,
                           total_items=ScrapedItem.query.count())


@bp.route("/scraping/<code>", methods=["POST"])
@admin_required
def scraping_save(code):
    s = ScrapeSource.query.filter_by(code=code).first_or_404()
    f = request.form
    lines = lambda name: [u.strip() for u in f.get(name, "").splitlines() if u.strip()]  # noqa: E731
    urls, listings = lines("urls"), lines("listing_urls")
    bad = [u for u in urls + listings if not same_site(u, f.get("base_url") or s.base_url)]
    if bad:
        flash(f"These URLs are not on {f.get('base_url') or s.base_url}: {', '.join(bad[:3])}", "error")
        return redirect(url_for("admin.scraping"))
    s.base_url = (f.get("base_url") or s.base_url).rstrip("/")
    s.urls, s.listing_urls = urls, listings
    s.terms_reviewed = bool(f.get("terms_reviewed"))
    s.enabled = bool(f.get("enabled")) and s.terms_reviewed
    s.live_search = bool(f.get("live_search"))
    if f.get("enabled") and not s.terms_reviewed:
        flash("Confirm that you reviewed the terms of use before switching the source on.", "error")
    audit(g.user, "scraper.update", "scrape_source", s.code, enabled=s.enabled, pages=len(urls), listings=len(listings))
    db.session.commit()
    flash(f"{s.name} saved.", "ok")
    return redirect(url_for("admin.scraping"))


@bp.route("/scraping/<code>/run", methods=["POST"])
@admin_required
def scraping_run(code):
    s = ScrapeSource.query.filter_by(code=code).first_or_404()
    run_id = start_background(s.id, "manual", request.form.get("query") or None)
    return jsonify({"run": run_id})


@bp.route("/scraping/runs/<int:run_id>")
@admin_required
def scraping_run_status(run_id):
    r = ScrapeRun.query.get_or_404(run_id)
    return jsonify({"status": r.status, "pages_done": r.pages_done, "pages_total": r.pages_total, "records": r.records, "message": r.message})


@bp.route("/scraping/test", methods=["POST"])
@admin_required
def scraping_test():
    """Read one page now (robots.txt still applies) and show what the parser finds, without saving items."""
    s = ScrapeSource.query.filter_by(code=request.form.get("source")).first_or_404()
    url = request.form.get("url", "").strip()
    if not same_site(url, s.base_url):
        return jsonify({"error": f"The URL must be on {s.base_url}"}), 400
    try:
        page = ADAPTERS[s.code].read(client(), url)
    except (Blocked, FetchError) as e:
        return jsonify({"error": str(e)}), 422
    return jsonify({"vendor": page["vendor"], "method": page["method"], "cached": page["cached"],
                    "items": [{"name": i["name"], "price": float(i["price"]), "category": i["category"]} for i in page["items"][:40]],
                    "count": len(page["items"])})


@bp.route("/scraping/items/<int:item_id>/match", methods=["POST"])
@admin_required
def scraping_match(item_id):
    it = ScrapedItem.query.get_or_404(item_id)
    same = request.form.get("decision") == "same"
    it.match_status = "same" if same else "different"
    if same and it.product_id:
        _upsert_price(it.product, _store_for(it.source), it.price, it.url)
    elif not same:
        it.product_id = None
    audit(g.user, "scraper.match", "scraped_item", it.id, decision=it.match_status)
    db.session.commit()
    return redirect(url_for("admin.scraping") + "#matches")


# ------------------------------------------------------------------ AI
@bp.route("/ai", methods=["GET", "POST"])
@admin_required
def ai():
    if request.method == "POST":
        if request.form.get("model"):
            for m in RecommendationModel.query.all():
                m.is_live = m.code == request.form["model"]
            audit(g.user, "model.live", "recommendation_model", request.form["model"])
            db.session.commit()
            flash(f"Live model set to {request.form['model']}", "ok")
        else:
            raw = [Decimal(request.form.get(k, "0")) for k in ("loc", "price", "pref", "rating")]
            total = sum(raw) or Decimal(1)
            w = [(x / total).quantize(Decimal("0.01")) for x in raw]
            w[0] += Decimal("1.00") - sum(w)             # keep the sum exactly 1.00 after rounding
            for old in RecommendationWeights.query.filter_by(is_active=True):
                old.is_active = False
            db.session.flush()
            db.session.add(RecommendationWeights(w_location=w[0], w_price=w[1], w_preference=w[2], w_rating=w[3], is_active=True))
            audit(g.user, "weights.update", "recommendation_weights", "active", weights=[str(x) for x in w])
            db.session.commit()
            flash("Weights saved. The customer app now ranks with them.", "ok")
        return redirect(url_for("admin.ai"))
    weights = catalog.active_weights()
    preview = catalog.dish_offers(None, "kabsa")
    return render_template("admin/ai.html", weights=weights, models=RecommendationModel.query.order_by(RecommendationModel.code).all(),
                           preview=preview, history=RecommendationWeights.query.order_by(RecommendationWeights.id.desc()).limit(5).all())


@bp.route("/audit")
@admin_required
def audit_log():
    return render_template("admin/audit.html", rows=AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all())


_ = (Product, StorePrice)
