"""Masarak — Smart Travel & Lifestyle Super-App (Flask + MySQL)."""
from functools import wraps

import click
from flask import Flask, abort, flash, g, redirect, request, session, url_for

from .config import Config
from .models import User, db


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.path))
        return view(*a, **kw)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.path))
        if g.user.role != "admin":
            abort(403)
        return view(*a, **kw)
    return wrapped


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    db.init_app(app)

    from .views import admin, api, auth, customer
    app.register_blueprint(auth.bp)
    app.register_blueprint(customer.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(api.bp)

    @app.before_request
    def load_user():
        uid = session.get("user_id")
        g.user = db.session.get(User, uid) if uid else None
        if g.user is not None and g.user.status != "active":
            session.clear()
            g.user = None
            flash("Your account is suspended. Contact support.", "error")

    @app.before_request
    def csrf_protect():
        import secrets
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        if request.method == "POST" and not app.config.get("TESTING_NO_CSRF"):
            sent = request.form.get("csrf") or request.headers.get("X-CSRF-Token")
            if sent != session.get("csrf"):
                abort(400, "Your session expired. Reload the page and try again.")

    @app.context_processor
    def inject():
        from .services.commerce import cart_totals, get_cart
        cart = get_cart() if g.get("user") else None
        return {"cart_count": cart_totals(cart)["count"] if cart else 0, "current_user": g.get("user")}

    @app.template_filter("sar")
    def sar(value, digits=None):
        v = float(value or 0)
        d = digits if digits is not None else (0 if v == int(v) else 2)
        return f"SAR {v:,.{d}f}"

    @app.template_filter("dt")
    def dt(value, fmt="%d %b %Y · %H:%M"):
        return value.strftime(fmt) if value else "—"

    @app.errorhandler(403)
    def forbidden(_):
        return ("<h1>403</h1><p>You do not have access to this page.</p><a href='/'>Home</a>", 403)

    # ------------------------------------------------------------ CLI
    @app.cli.command("init-db")
    @click.option("--drop", is_flag=True, help="Drop all tables first")
    def init_db(drop):
        """Create the MySQL tables."""
        if drop:
            db.drop_all()
        db.create_all()
        click.echo("Tables created.")

    @app.cli.command("seed")
    def seed_cmd():
        """Load demo data (places, providers, menus, products, users, orders)."""
        from .seed import seed
        seed()
        click.echo("Demo data loaded. Customer: sara@example.com / masarak123 · Admin: admin@masarak.sa / admin123")

    @app.cli.command("scrape")
    @click.argument("source", required=False)
    @click.option("--query", default=None, help="Only keep items matching this text")
    def scrape_cmd(source, query):
        """Run the scrapers now (all enabled sources, or one: hungerstation | ninja)."""
        from .models import ScrapeRun, ScrapeSource
        from .scraping.service import run_source
        q = ScrapeSource.query.filter_by(code=source) if source else ScrapeSource.query.filter_by(enabled=True)
        for s in q.all():
            run = db.session.get(ScrapeRun, run_source(s.id, "manual", query))
            click.echo(f"{s.name}: {run.status} · {run.records} items from {run.pages_done}/{run.pages_total} pages"
                       + (f"\n  {run.message}" if run.message else ""))

    if app.config["SCRAPER_SCHEDULE_ENABLED"] and not app.testing:
        from apscheduler.schedulers.background import BackgroundScheduler
        from .scraping.service import scheduled_crawl
        sched = BackgroundScheduler(timezone="Asia/Riyadh", daemon=True)
        sched.add_job(scheduled_crawl, "cron", hour=app.config["SCRAPER_SCHEDULE_HOUR"], args=[app], id="nightly-crawl")
        sched.start()

    return app
