"""Match scraped names to Masarak dishes and grocery products (RapidFuzz)."""
import re

from rapidfuzz import fuzz, process

DISH_KEYWORDS = {
    "kabsa": ["kabsa", "kabsah", "kabse", "machboos", "كبسة", "كبسه", "مكبوس"],
    "mandi": ["mandi", "mendi", "مندي"],
    "grill": ["mixed grill", "grill", "kebab", "kabab", "tawook", "مشاوي", "مشويات", "كباب", "تاووق"],
    "shawarma": ["shawarma", "shawerma", "شاورما", "شاورمة"],
    "burger": ["burger", "برجر", "برقر"],
    "jareesh": ["jareesh", "jarish", "جريش"],
    "margoog": ["margoog", "marqooq", "مرقوق"],
    "falafel": ["falafel", "فلافل"],
}
UNIT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gm|l|ml|ltr|litre|liter|pcs|pieces|x)\b", re.I)


def normalize(text):
    t = (text or "").lower()
    t = UNIT_RE.sub(lambda m: f"{m.group(1).replace(',', '.')}{m.group(2)[:2].replace('lt', 'l')}", t)
    t = re.sub(r"[^\w\s.؀-ۿ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def dish_of(name):
    n = normalize(name)
    for key, words in DISH_KEYWORDS.items():
        if any(w in n for w in words):
            return key
    return None


def match_product(name, products, auto_at=90, review_at=70):
    """Return (product, score 0-1, status) with status auto | pending | none."""
    if not products:
        return None, 0.0, "none"
    choices = {p.id: normalize(f"{p.name} {p.unit}") for p in products}
    best = process.extractOne(normalize(name), choices, scorer=fuzz.token_set_ratio)
    if not best:
        return None, 0.0, "none"
    _, sc, pid = best
    product = next(p for p in products if p.id == pid)
    if sc >= auto_at:
        return product, sc / 100, "auto"
    if sc >= review_at:
        return product, sc / 100, "pending"
    return None, sc / 100, "none"


def matches_query(name, query):
    """Live search filter: keyword dish match, substring, or fuzzy partial match."""
    q = normalize(query)
    if not q:
        return True
    n = normalize(name)
    dq = dish_of(query)
    if dq and dish_of(name) == dq:
        return True
    return q in n or fuzz.partial_ratio(q, n) >= 85
