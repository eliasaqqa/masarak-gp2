"""Running scrapes: scheduled/manual crawls and real-time (live) searches.

Live search flow (customer searches "kabsa" or "milk"):
  1. recent rows (inside the cache window) that match the query are returned at once;
  2. otherwise a background run starts and the browser polls /api/live/runs/<id> until it finishes.
"""
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import urlparse

from flask import current_app

from ..models import Product, Provider, ScrapedItem, ScrapeRun, ScrapeSource, StorePrice, PriceHistory, db, now
from .adapters import ADAPTERS
from .http import Blocked, FetchError, PoliteClient
from .matcher import dish_of, match_product, matches_query

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="scraper")
_running = {}                  # (source_id, query) -> run_id, so the same live search is not started twice
_lock = threading.Lock()
MAX_PAGES_PER_RUN = 40


def client():
    c = current_app.config
    return PoliteClient(c["SCRAPER_USER_AGENT"], c["SCRAPER_DELAY_SECONDS"], c["SCRAPER_TIMEOUT_SECONDS"], c["SCRAPER_CACHE_MINUTES"])


def same_site(url, base):
    h, b = urlparse(url).netloc.lower(), urlparse(base).netloc.lower()
    strip = lambda x: x[4:] if x.startswith("www.") else x  # noqa: E731
    return url.startswith("https://") and strip(h) == strip(b)


def check_ready(source):
    if not source.terms_reviewed:
        return "Review this source's terms of use before scraping it."
    if not source.enabled:
        return "This source is switched off."
    if not (source.urls or source.listing_urls):
        return "Add at least one page URL for this source."
    return None


# ---------------------------------------------------------------- one run
def run_source(source_id, trigger="manual", query=None, run_id=None):
    """Crawl one source. Runs inside an app context (also from background threads)."""
    source = db.session.get(ScrapeSource, source_id)
    adapter = ADAPTERS[source.code]
    run = db.session.get(ScrapeRun, run_id) if run_id else None
    if run is None:
        run = ScrapeRun(source_id=source.id, trigger=trigger, search_query=query)
        db.session.add(run)
        db.session.commit()
    problem = check_ready(source)
    if problem:
        run.status, run.message, run.finished_at = "blocked", problem, now()
        db.session.commit()
        return run.id

    http, errors, pages = client(), [], []
    try:
        for listing in source.listing_urls or []:
            if same_site(listing, source.base_url):
                try:
                    pages += adapter.discover(http, listing)
                except (Blocked, FetchError) as e:
                    errors.append(str(e))
        pages = list(dict.fromkeys([u for u in (source.urls or []) + pages if same_site(u, source.base_url) and adapter.accepts(u)]))[:MAX_PAGES_PER_RUN]
        run.pages_total = len(pages)
        db.session.commit()

        products = Product.query.all() if source.kind == "grocery" else []
        store = _store_for(source) if source.kind == "grocery" else None
        for url in pages:
            try:
                page = adapter.read(http, url)
            except Blocked as e:
                errors.append(str(e))
                run.pages_done += 1
                db.session.commit()
                continue
            except FetchError as e:
                errors.append(str(e))
                run.pages_done += 1
                db.session.commit()
                continue
            for row in page["items"]:
                if query and not matches_query(row["name"], query):
                    continue
                item = ScrapedItem(run_id=run.id, source_id=source.id, kind=source.kind, vendor=page["vendor"][:160],
                                   name=row["name"][:255], category=(row.get("category") or "")[:120] or None,
                                   price=row["price"], url=url[:500])
                if source.kind == "restaurant":
                    item.dish_key = dish_of(row["name"])
                else:
                    product, sc, status = match_product(row["name"], products)
                    item.product_id, item.match_score, item.match_status = (product.id if product else None), round(sc, 3), status
                    if status == "auto" and store:
                        _upsert_price(product, store, row["price"], url)
                db.session.add(item)
                run.records += 1
            run.pages_done += 1
            db.session.commit()
        run.status = "success" if not errors else ("partial" if run.records else ("blocked" if all("robots" in e or "refused" in e for e in errors) else "failed"))
        run.message = "\n".join(errors[:20]) or None
    except Exception as e:  # noqa: BLE001 — record any unexpected crash on the run
        db.session.rollback()
        run = db.session.get(ScrapeRun, run.id)
        run.status, run.message = "failed", f"{e.__class__.__name__}: {e}"
    run.finished_at = now()
    db.session.commit()
    return run.id


def _store_for(source):
    """Scraped grocery prices of a source appear in the comparison as their own store."""
    store = Provider.query.filter_by(code=source.code).first()
    if not store:
        store = Provider(code=source.code, category="grocery_store", name=source.name, name_ar=source.name, source="scraped",
                         delivery_fee=0, min_order=0, is_visible=True)
        db.session.add(store)
        db.session.flush()
    return store


def _upsert_price(product, store, price, url):
    sp = db.session.get(StorePrice, (product.id, store.id))
    if sp is None:
        db.session.add(StorePrice(product_id=product.id, store_id=store.id, price=price, source_url=url[:500], scraped_at=now()))
        db.session.add(PriceHistory(product_id=product.id, store_id=store.id, old_price=None, new_price=price))
    elif sp.price != price:
        db.session.add(PriceHistory(product_id=product.id, store_id=store.id, old_price=sp.price, new_price=price))
        sp.price, sp.source_url, sp.scraped_at = price, url[:500], now()
    else:
        sp.scraped_at = now()


# ---------------------------------------------------------------- background + live search
def start_background(source_id, trigger="manual", query=None):
    app = current_app._get_current_object()
    key = (source_id, (query or "").lower())
    with _lock:
        if key in _running:
            return _running[key]
        # create the run row first so the caller can poll it straight away
        run = ScrapeRun(source_id=source_id, trigger=trigger, search_query=query, status="running")
        db.session.add(run)
        db.session.commit()
        run_id = run.id
        _running[key] = run_id

    def job():
        with app.app_context():
            try:
                run_source(source_id, trigger, query, run_id=run_id)
            finally:
                db.session.remove()
                with _lock:
                    _running.pop(key, None)
    _executor.submit(job)
    return run_id


def recent_items(kind, query, minutes=None):
    minutes = minutes or current_app.config["SCRAPER_CACHE_MINUTES"]
    since = now() - timedelta(minutes=minutes)
    rows = (ScrapedItem.query.join(ScrapeSource).filter(ScrapedItem.kind == kind, ScrapedItem.scraped_at >= since, ScrapeSource.enabled)
            .order_by(ScrapedItem.scraped_at.desc()).limit(2000).all())
    seen, out = set(), []
    for r in rows:
        if matches_query(r.name, query) and (r.vendor, r.name, r.price) not in seen:
            seen.add((r.vendor, r.name, r.price))
            out.append(r)
    return sorted(out, key=lambda r: r.price)


def live_search(kind, query):
    """Return {'items': [...], 'runs': [...], 'sources': [...]} — runs are still in progress when not empty."""
    sources = ScrapeSource.query.filter_by(kind=kind, live_search=True).all()
    status = []
    runs = []
    cached = recent_items(kind, query)
    for s in sources:
        problem = check_ready(s)
        status.append({"code": s.code, "name": s.name, "ready": problem is None, "problem": problem})
        if problem is None and not any(i.source_id == s.id for i in cached):
            runs.append(start_background(s.id, "live", query))
    return {"items": cached, "runs": runs, "sources": status}


def item_json(i):
    return {"source": i.source.name, "vendor": i.vendor, "name": i.name, "category": i.category, "price": float(i.price),
            "url": i.url, "dish": i.dish_key, "product": i.product.name if i.product else None,
            "scraped_at": i.scraped_at.strftime("%H:%M")}


def scheduled_crawl(app):
    with app.app_context():
        for s in ScrapeSource.query.filter_by(enabled=True, terms_reviewed=True).all():
            run_source(s.id, "schedule")
