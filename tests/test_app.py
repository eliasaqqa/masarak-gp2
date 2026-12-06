"""End-to-end flows through the Flask test client.

Uses DATABASE_URL (MySQL) when TEST_DATABASE_URL is set, else an in-memory SQLite database.
"""
import os
import re

import pytest

from masarak import create_app
from masarak.models import Order, ScrapeSource, Wallet, db
from masarak.scraping import http as scraping_http


@pytest.fixture()
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": os.getenv("TEST_DATABASE_URL", "sqlite://"),
                      "SQLALCHEMY_ENGINE_OPTIONS": {}, "SCRAPER_DELAY_SECONDS": 0})
    with app.app_context():
        db.drop_all()
        db.create_all()
        from masarak.seed import seed
        seed(orders=False)
        yield app
        db.session.remove()


def csrf(client):
    html = client.get("/login").get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


def login(client, email="sara@example.com", pw="masarak123"):
    token = csrf(client)
    client.post("/login", data={"identifier": email, "password": pw, "csrf": token})
    return client.post("/otp", data={"d": list("123456"), "csrf": client.get("/otp").get_data(as_text=True).split('name="csrf" value="')[1].split('"')[0]})


def token_of(resp):
    return resp.get_data(as_text=True).split('name="csrf" value="')[1].split('"')[0]


def test_post_without_csrf_is_rejected(app):
    c = app.test_client()
    assert c.post("/login", data={"identifier": "x", "password": "y"}).status_code == 400


def test_login_otp_and_home(app):
    c = app.test_client()
    r = login(c)
    assert r.status_code == 302
    home = c.get("/").get_data(as_text=True)
    assert "Sara" in home and "Recommended for you" in home


def test_wrong_password_and_admin_guard(app):
    c = app.test_client()
    t = csrf(c)
    r = c.post("/login", data={"identifier": "sara@example.com", "password": "nope", "csrf": t})
    assert "incorrect" in r.get_data(as_text=True)
    login(c)
    assert c.get("/admin/").status_code == 403


def test_food_order_with_3ds(app):
    c = app.test_client()
    login(c)
    page = c.get("/restaurant/1")
    t = token_of(page)
    c.post("/cart/food", data={"restaurant": 1, "item": 1, "delta": 1, "csrf": t})
    c.post("/cart/food", data={"restaurant": 1, "item": 3, "delta": 1, "csrf": t})
    chk = c.get("/checkout").get_data(as_text=True)
    assert "SAR 115.00" in chk                                   # 34 + 72 + 7 delivery + 2 service
    card = re.search(r'value="(card:\d+)"', chk).group(1)
    r = c.post("/checkout", data={"method": card, "address": "olaya", "csrf": t})
    assert "/pay/" in r.headers["Location"]
    bad = c.post(r.headers["Location"], data={"otp": "0000", "csrf": t}).get_data(as_text=True)
    assert "rejected" in bad
    ok = c.post(r.headers["Location"], data={"otp": "1234", "csrf": t})
    assert "/orders/MS-" in ok.headers["Location"]
    o = Order.query.one()
    assert float(o.total) == 115.0 and o.status == "placed"


def test_wallet_payment_and_cancel_refund(app):
    c = app.test_client()
    login(c)
    t = token_of(c.get("/ride"))
    c.post("/ride", data={"from": "ayu", "to": "kkia", "csrf": t})
    r = c.post("/checkout", data={"method": "wallet", "csrf": t})
    o = Order.query.one()
    w = db.session.get(Wallet, o.user_id)
    before = float(w.balance)
    c.post(f"/orders/{o.number}/cancel", data={"csrf": t})
    db.session.refresh(w)
    assert float(w.balance) == before + float(o.total)
    assert db.session.get(Order, o.id).status == "cancelled"
    assert r.status_code == 302


def test_grocery_comparison_numbers(app):
    c = app.test_client()
    login(c)
    html = c.get("/grocery").get_data(as_text=True)
    assert "SAR 71.30" in html and "SAR 78.80" in html and "SAR 84.20" in html


def test_live_search_reports_disabled_sources(app):
    c = app.test_client()
    login(c)
    res = c.get("/api/live?kind=restaurant&q=kabsa").get_json()
    assert res["runs"] == [] and res["sources"][0]["ready"] is False


def test_scrape_run_obeys_robots(app, monkeypatch):
    """A run against a site whose robots.txt disallows the page records 'blocked' and saves nothing."""
    class Resp:
        def __init__(self, code, text=""):
            self.status_code, self.text, self.encoding = code, text, "utf-8"

    class FakeSession:
        headers = {}
        def get(self, url, timeout=None):
            if url.endswith("/robots.txt"):
                return Resp(200, "User-agent: *\nDisallow: /sa-en/restaurant/")
            raise AssertionError("page must not be fetched when robots.txt disallows it")

    monkeypatch.setattr(scraping_http.requests, "Session", lambda: FakeSession())
    scraping_http.PoliteClient._robots.clear()
    s = ScrapeSource.query.filter_by(code="hungerstation").one()
    s.terms_reviewed, s.enabled = True, True
    db.session.commit()
    from masarak.scraping.service import run_source
    from masarak.models import ScrapeRun
    run = db.session.get(ScrapeRun, run_source(s.id))
    assert run.status == "blocked" and run.records == 0


def test_scrape_run_saves_items(app, monkeypatch):
    class Resp:
        def __init__(self, code, text=""):
            self.status_code, self.text, self.encoding = code, text, "utf-8"

    page = ('<html><head><meta property="og:title" content="Kabsa House | HungerStation"></head><body>'
            '<div><h3>Chicken Kabsa</h3><span>33.0 SR</span></div><div><h3>Lamb Mandi</h3><span>55.0 SR</span></div></body></html>')

    class FakeSession:
        headers = {}
        def get(self, url, timeout=None):
            return Resp(404) if url.endswith("/robots.txt") else Resp(200, page)

    monkeypatch.setattr(scraping_http.requests, "Session", lambda: FakeSession())
    scraping_http.PoliteClient._robots.clear()
    s = ScrapeSource.query.filter_by(code="hungerstation").one()
    s.terms_reviewed, s.enabled, s.urls = True, True, s.urls[:1]
    db.session.commit()
    from masarak.scraping.service import run_source, recent_items
    from masarak.models import ScrapeRun
    run = db.session.get(ScrapeRun, run_source(s.id, "live", "kabsa"))
    assert run.status == "success" and run.records == 1
    items = recent_items("restaurant", "kabsa")
    assert items[0].vendor == "Kabsa House" and items[0].dish_key == "kabsa" and float(items[0].price) == 33.0
