"""Turn a menu / product page into rows of {name, price, category}.

Three strategies, tried in order, because sites change their markup:
  1. embedded app data (<script id="__NEXT_DATA__"> or other JSON blobs)
  2. schema.org JSON-LD (Menu, MenuItem, Product, Offer)
  3. visible text: each price such as "25.0 SR" / "SAR 25" / "٢٥ ر.س" paired with the nearest item name
"""
import json
import re
from decimal import Decimal, InvalidOperation

from bs4 import BeautifulSoup

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")
PRICE_RE = re.compile(
    r"(?:(?:SAR|SR|ر\.?\s?س\.?|﷼)\s*([0-9٠-٩]+(?:[.,٫][0-9٠-٩]{1,2})?))|(?:([0-9٠-٩]+(?:[.,٫][0-9٠-٩]{1,2})?)\s*(?:SAR|SR|ر\.?\s?س\.?|﷼|ريال))",
    re.IGNORECASE,
)
NAME_KEYS = ("name", "title", "item_name", "product_name", "displayName", "display_name")
PRICE_KEYS = ("price", "final_price", "finalPrice", "sale_price", "salePrice", "amount", "original_price", "originalPrice", "unit_price")


def to_price(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        p = Decimal(str(value))
    else:
        text = str(value).translate(ARABIC_DIGITS).replace(",", ".")
        m = re.search(r"\d+(?:\.\d{1,2})?", text)
        if not m:
            return None
        try:
            p = Decimal(m.group(0))
        except InvalidOperation:
            return None
    if p <= 0 or p > 10000:
        return None
    return p.quantize(Decimal("0.01"))


def find_prices(text):
    out = []
    for m in PRICE_RE.finditer(text or ""):
        p = to_price(m.group(1) or m.group(2))
        if p:
            out.append(p)
    return out


def clean(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


# ----------------------------------------------------------------- 1. embedded JSON
def _walk(node, category=None, out=None, depth=0):
    out = [] if out is None else out
    if depth > 40:
        return out
    if isinstance(node, dict):
        name = next((node[k] for k in NAME_KEYS if isinstance(node.get(k), str) and node.get(k).strip()), None)
        price = None
        for k in PRICE_KEYS:
            v = node.get(k)
            if isinstance(v, dict):                       # {"price": {"amount": 25}}
                v = next((v.get(x) for x in ("amount", "value", "price") if x in v), None)
            price = to_price(v)
            if price:
                break
        if name and price and len(name) <= 160:
            out.append({"name": clean(name), "price": price, "category": category})
        child_cat = name if (name and not price and any(isinstance(v, list) for v in node.values())) else category
        for v in node.values():
            if isinstance(v, (dict, list)):
                _walk(v, child_cat, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            _walk(v, category, out, depth + 1)
    return out


def from_embedded_json(soup):
    rows = []
    for tag in soup.find_all("script"):
        text = tag.string or tag.get_text() or ""
        if tag.get("id") == "__NEXT_DATA__" or tag.get("type") == "application/json":
            try:
                rows += _walk(json.loads(text))
            except (ValueError, TypeError):
                continue
    return rows


# ----------------------------------------------------------------- 2. JSON-LD
def from_json_ld(soup):
    rows = []

    def visit(node, category=None):
        if isinstance(node, list):
            for n in node:
                visit(n, category)
            return
        if not isinstance(node, dict):
            return
        types = node.get("@type")
        types = types if isinstance(types, list) else [types]
        if "MenuSection" in types:
            category = node.get("name") or category
        if any(t in ("MenuItem", "Product") for t in types) and node.get("name"):
            offers = node.get("offers") or {}
            offers = offers[0] if isinstance(offers, list) and offers else offers
            price = to_price(offers.get("price") if isinstance(offers, dict) else None)
            if price:
                rows.append({"name": clean(node["name"]), "price": price, "category": category})
        for k in ("hasMenu", "hasMenuSection", "hasMenuItem", "itemListElement", "item", "@graph", "mainEntity"):
            if k in node:
                visit(node[k], category)

    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            visit(json.loads(tag.string or tag.get_text() or ""))
        except (ValueError, TypeError):
            continue
    return rows


# ----------------------------------------------------------------- 3. visible text
def from_text(soup):
    rows, seen = [], set()
    for el in soup.find_all(string=PRICE_RE):
        prices = find_prices(str(el))
        if not prices:
            continue
        container = el.parent
        name = None
        for _ in range(5):                       # climb until the block also holds a name
            if container is None:
                break
            lines = [clean(t) for t in container.stripped_strings]
            names = [t for t in lines if not PRICE_RE.search(t) and 2 < len(t) <= 120 and not re.fullmatch(r"[\d\W_]+", t)]
            if names:
                name = names[0]
                break
            container = container.parent
        if not name:
            continue
        heading = None
        section = container.find_parent(["section", "div"]) if container else None
        if section:
            h = section.find_previous(["h2", "h3"])
            heading = clean(h.get_text()) if h else None
        key = (name.lower(), prices[0])
        if key not in seen:
            seen.add(key)
            rows.append({"name": name, "price": prices[0], "category": heading})
    return rows


def vendor_name(soup):
    for sel in (("meta", {"property": "og:title"}), ("meta", {"name": "twitter:title"})):
        tag = soup.find(*sel)
        if tag and tag.get("content"):
            return clean(re.split(r"\s[|\-–]\s", tag["content"])[0])
    h1 = soup.find("h1")
    if h1 and clean(h1.get_text()):
        return clean(h1.get_text())
    return clean(re.split(r"\s[|\-–]\s", soup.title.get_text())[0]) if soup.title else "Unknown"


def parse_page(html):
    soup = BeautifulSoup(html, "html.parser")
    for method, fn in (("embedded_json", from_embedded_json), ("json_ld", from_json_ld), ("text", from_text)):
        rows = fn(soup)
        if rows:
            uniq, seen = [], set()
            for r in rows:
                k = (r["name"].lower(), r["price"])
                if k not in seen:
                    seen.add(k)
                    uniq.append(r)
            return {"vendor": vendor_name(soup), "items": uniq, "method": method}
    return {"vendor": vendor_name(soup), "items": [], "method": None}


def links(html, base, pattern):
    from urllib.parse import urljoin
    soup = BeautifulSoup(html, "html.parser")
    found = []
    for a in soup.find_all("a", href=True):
        url = urljoin(base, a["href"]).split("#")[0].split("?")[0]
        if re.search(pattern, url) and url not in found:
            found.append(url)
    return found
