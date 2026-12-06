"""Polite HTTP client for the scrapers.

Rules applied to every request:
  * robots.txt is read first and obeyed (RFC 9309: 4xx = allowed, 5xx/unreachable = disallowed)
  * one request per host every SCRAPER_DELAY_SECONDS seconds
  * an identifying User-Agent
  * pages are cached in MySQL (page_cache) for SCRAPER_CACHE_MINUTES, so a page is never re-fetched inside that window
"""
import hashlib
import threading
import time
import urllib.robotparser
from datetime import timedelta
from urllib.parse import urlparse

import requests

from ..models import PageCache, db, now


class Blocked(Exception):
    """robots.txt (or the site) does not allow this page."""


class FetchError(Exception):
    pass


class PoliteClient:
    _robots = {}            # host -> (RobotFileParser | "disallow-all", fetched_at)
    _last_hit = {}          # host -> time.monotonic()
    _lock = threading.Lock()

    def __init__(self, user_agent, delay=3.0, timeout=12.0, cache_minutes=10, session=None):
        self.user_agent = user_agent
        self.delay = delay
        self.timeout = timeout
        self.cache_minutes = cache_minutes
        self.http = session or requests.Session()
        self.http.headers.update({"User-Agent": user_agent, "Accept-Language": "en,ar;q=0.8",
                                  "Accept": "text/html,application/xhtml+xml"})

    # ---------------------------------------------------------- robots.txt
    def allowed(self, url):
        parts = urlparse(url)
        host = f"{parts.scheme}://{parts.netloc}"
        cached = self._robots.get(host)
        if not cached or time.time() - cached[1] > (600 if cached[0] == "unreachable" else 24 * 3600):
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.http.get(host + "/robots.txt", timeout=self.timeout)
                if r.status_code >= 500:
                    rp = "disallow-all"
                elif r.status_code >= 400:
                    rp.parse([])                      # no robots.txt → everything allowed
                else:
                    rp.parse(r.text.splitlines())
            except requests.RequestException:
                rp = "unreachable"                    # cannot read the rules → do not crawl (retried after 10 min)
            cached = (rp, time.time())
            self._robots[host] = cached
        rp = cached[0]
        return rp not in ("disallow-all", "unreachable") and rp.can_fetch(self.user_agent, url)

    def crawl_delay(self, url):
        host = "{0.scheme}://{0.netloc}".format(urlparse(url))
        rp = self._robots.get(host, (None,))[0]
        d = rp.crawl_delay(self.user_agent) if rp not in (None, "disallow-all", "unreachable") else None
        return max(self.delay, float(d or 0))

    # ---------------------------------------------------------- fetch
    def _wait_turn(self, url):
        host = urlparse(url).netloc
        with self._lock:
            wait = self._last_hit.get(host, 0) + self.crawl_delay(url) - time.monotonic()
            self._last_hit[host] = time.monotonic() + max(0, wait)
        if wait > 0:
            time.sleep(wait)

    def get(self, url, use_cache=True):
        key = hashlib.sha256(url.encode()).hexdigest()
        if use_cache:
            hit = db.session.get(PageCache, key)
            if hit and hit.fetched_at > now() - timedelta(minutes=self.cache_minutes):
                return hit.body, True
        if not self.allowed(url):
            state = self._robots.get("{0.scheme}://{0.netloc}".format(urlparse(url)), (None,))[0]
            if state == "unreachable":
                raise Blocked(f"could not reach {urlparse(url).netloc} to read robots.txt (check the server's internet access)")
            if state == "disallow-all":
                raise Blocked(f"{urlparse(url).netloc}/robots.txt returned a server error, so nothing is crawled")
            raise Blocked(f"robots.txt does not allow {url}")
        self._wait_turn(url)
        try:
            r = self.http.get(url, timeout=self.timeout)
        except requests.RequestException as e:
            raise FetchError(f"{url}: {e.__class__.__name__}") from e
        if r.status_code in (401, 403, 429):
            raise Blocked(f"{url}: the site refused the request (HTTP {r.status_code})")
        if r.status_code >= 400:
            raise FetchError(f"{url}: HTTP {r.status_code}")
        r.encoding = r.encoding or "utf-8"
        row = db.session.get(PageCache, key) or PageCache(url_hash=key, url=url[:500])
        row.status_code, row.body, row.fetched_at = r.status_code, r.text, now()
        db.session.merge(row)
        db.session.commit()
        return r.text, False
