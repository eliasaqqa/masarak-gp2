"""Search, recommendation and price comparison (GP1 weighted score)."""
import math
from datetime import datetime

from ..models import MenuItem, Place, Product, Provider, RecommendationWeights, StorePrice, db

DISH_NAMES = {
    "kabsa": ("Kabsa", "كبسة"), "mandi": ("Mandi", "مندي"), "grill": ("Mixed grill", "مشاوي"),
    "shawarma": ("Shawarma", "شاورما"), "burger": ("Burger", "برجر"), "jareesh": ("Jareesh", "جريش"),
    "margoog": ("Margoog", "مرقوق"), "falafel": ("Falafel", "فلافل"),
}
DEFAULT_BASKET = {"milk": 1, "rice": 1, "eggs": 1, "bread": 1, "water": 1}


def km_between(a_lat, a_lng, b_lat, b_lng):
    r = 6371.0
    a_lat, a_lng, b_lat, b_lng = map(float, (a_lat, a_lng, b_lat, b_lng))
    d_lat, d_lng = math.radians(b_lat - a_lat), math.radians(b_lng - a_lng)
    h = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(a_lat)) * math.cos(math.radians(b_lat)) * math.sin(d_lng / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def home_of(user):
    place = user.prefs.home if user and user.prefs and user.prefs.home else None
    return place or Place.query.filter_by(code="olaya").first()


def active_weights():
    w = RecommendationWeights.query.filter_by(is_active=True).order_by(RecommendationWeights.id.desc()).first()
    if not w:
        return {"loc": 0.30, "price": 0.25, "pref": 0.25, "rating": 0.20}
    return {"loc": float(w.w_location), "price": float(w.w_price), "pref": float(w.w_preference), "rating": float(w.w_rating)}


def score(rows, *, price, dist, rating, pref, user, weights=None):
    """Score = wL·Location + wP·Price + wU·Preference + wR·Rating, each factor in [0, 1]."""
    if not rows:
        return rows
    w = weights or active_weights()
    prices = [float(price(r)) for r in rows]
    lo, hi = min(prices), max(prices)
    personalised = not (user and user.prefs) or user.prefs.personalised
    for r in rows:
        f_loc = max(0.0, 1 - float(dist(r)) / 12)
        f_price = 1.0 if hi == lo else 1 - (float(price(r)) - lo) / (hi - lo)
        f_pref = pref(r) if personalised else 0.5
        f_rating = min(1.0, max(0.0, (float(rating(r) or 3) - 3) / 2))
        r["score"] = round(100 * (w["loc"] * f_loc + w["price"] * f_price + w["pref"] * f_pref + w["rating"] * f_rating))
        r["factors"] = {"loc": f_loc, "price": f_price, "pref": f_pref, "rating": f_rating}
    return rows


def _likes(user, tags):
    cuisines = (user.prefs.cuisines if user and user.prefs else None) or []
    return 1.0 if set(tags or []) & set(cuisines) else 0.3


def dishes():
    keys = {k for (k,) in db.session.query(MenuItem.dish_key).join(Provider).filter(Provider.is_visible).distinct()}
    return [{"key": k, "name": DISH_NAMES[k][0], "name_ar": DISH_NAMES[k][1]} for k in DISH_NAMES if k in keys]


def dish_offers(user, dish, sort="value"):
    home = home_of(user)
    rows = []
    for r in Provider.query.filter_by(category="restaurant", is_visible=True):
        items = [m for m in r.menu if m.dish_key == dish and m.is_available]
        if not items:
            continue
        item = min(items, key=lambda m: m.price)
        dist = km_between(home.lat, home.lng, r.lat, r.lng)
        rows.append({"restaurant": r, "item": item, "price": float(item.price), "total": float(item.price + r.delivery_fee),
                     "distance": dist, "eta": round(r.prep_minutes + dist * 3), "rating": float(r.rating or 0)})
    score(rows, price=lambda o: o["total"], dist=lambda o: o["distance"], rating=lambda o: o["rating"],
          pref=lambda o: _likes(user, o["restaurant"].tags), user=user)
    key = {"value": lambda o: -o["score"], "cheapest": lambda o: o["total"], "fastest": lambda o: o["eta"], "rating": lambda o: -o["rating"]}
    return sorted(rows, key=key.get(sort, key["value"]))


def recommended_restaurants(user, limit=3):
    home = home_of(user)
    rows = []
    for r in Provider.query.filter_by(category="restaurant", is_visible=True):
        mains = [m.price for m in r.menu if m.dish_key not in ("drink", "dessert", "fries")]
        rows.append({"restaurant": r, "distance": km_between(home.lat, home.lng, r.lat, r.lng),
                     "min_price": float(min(mains)) if mains else 0.0, "rating": float(r.rating or 0)})
    score(rows, price=lambda o: o["min_price"] + float(o["restaurant"].delivery_fee), dist=lambda o: o["distance"],
          rating=lambda o: o["rating"], pref=lambda o: _likes(user, o["restaurant"].tags), user=user)
    for o in rows:
        f = o["factors"]
        o["reason"] = ("Because you like " + o["restaurant"].cuisine + " food") if f["pref"] >= 1 else \
            "Close to you" if f["loc"] > 0.8 else "Good price" if f["price"] > 0.8 else "Top rated"
    return sorted(rows, key=lambda o: -o["score"])[:limit]


def hotels(user, near_code=None, max_price=1000, sort="match"):
    near = Place.query.filter_by(code=near_code).first() if near_code else home_of(user)
    budget = user.prefs.budget if user and user.prefs else "mid"
    rows = [{"hotel": h, "distance": km_between(near.lat, near.lng, h.lat, h.lng), "price": float(h.price_night), "rating": float(h.rating or 0)}
            for h in Provider.query.filter_by(category="hotel", is_visible=True) if float(h.price_night) <= max_price]
    score(rows, price=lambda o: o["price"], dist=lambda o: o["distance"], rating=lambda o: o["rating"], user=user,
          pref=lambda o: (1.0 if o["price"] < 400 else 0.2) if budget == "low" else (1.0 if o["price"] > 450 else 0.4) if budget == "high" else 0.6)
    key = {"match": lambda o: -o["score"], "price": lambda o: o["price"], "rating": lambda o: -o["rating"], "distance": lambda o: o["distance"]}
    return sorted(rows, key=key.get(sort, key["match"]))


def ride_quotes(from_code, to_code, at=None):
    a, b = Place.query.filter_by(code=from_code).first(), Place.query.filter_by(code=to_code).first()
    if not a or not b:
        raise ValueError("Choose a pickup and a destination.")
    if a.id == b.id:
        raise ValueError("Pickup and destination must be different.")
    km = km_between(a.lat, a.lng, b.lat, b.lng) * 1.3                 # road factor
    hour = (at or datetime.now()).hour
    surge = 1.2 if 17 <= hour < 21 else 1.0                             # evening peak
    minutes = km / (28 if surge > 1 else 40) * 60 + 3
    quotes = []
    for p in Provider.query.filter_by(category="ride", is_visible=True):
        price = round((float(p.base_fare) + float(p.per_km) * km + float(p.per_minute) * minutes) * surge)
        quotes.append({"provider": p, "km": round(km, 1), "minutes": round(minutes), "surge": surge, "price": price,
                       "eta": p.eta_minutes, "rating": float(p.rating or 0)})
    score(quotes, price=lambda q: q["price"], dist=lambda q: q["eta"] / 2, rating=lambda q: q["rating"], pref=lambda q: 0.5, user=None)
    return sorted(quotes, key=lambda q: q["price"]), a, b


def compare_basket(basket):
    ids = {code: qty for code, qty in basket.items() if qty > 0}
    products = {p.code: p for p in Product.query.filter(Product.code.in_(ids)).all()}
    stores = Provider.query.filter_by(category="grocery_store", is_visible=True).all()
    prices = {(sp.product_id, sp.store_id): sp for sp in StorePrice.query.filter(StorePrice.store_id.in_([s.id for s in stores]))}
    result, cheapest = [], {}
    for s in stores:
        lines, missing = [], 0
        for code, qty in ids.items():
            p = products.get(code)
            sp = prices.get((p.id, s.id)) if p else None
            if not sp:
                missing += 1
                continue
            lines.append({"product": p, "qty": qty, "price": float(sp.price), "line": round(float(sp.price) * qty, 2), "scraped_at": sp.scraped_at})
        items = round(sum(l["line"] for l in lines), 2)
        result.append({"store": s, "lines": lines, "items": items, "delivery": float(s.delivery_fee), "missing": missing,
                       "total": round(items + float(s.delivery_fee), 2), "below_min": items < float(s.min_order)})
    for code in ids:
        p = products.get(code)
        options = [(prices[(p.id, s.id)].price, s) for s in stores if p and (p.id, s.id) in prices]
        if options:
            cheapest[code] = min(options, key=lambda o: o[0])[1].id
    result.sort(key=lambda r: (r["missing"], r["total"]))
    split_stores = set(cheapest.values())
    split_items = sum(float(prices[(products[c].id, sid)].price) * ids[c] for c, sid in cheapest.items())
    split_total = round(split_items + sum(float(s.delivery_fee) for s in stores if s.id in split_stores), 2)
    return {"stores": result, "cheapest": cheapest, "products": products, "count": sum(ids.values()),
            "split": {"stores": [s for s in stores if s.id in split_stores], "total": split_total}}


def search(q):
    q = (q or "").strip().lower()
    if not q:
        return []
    out = []
    for r in Provider.query.filter_by(category="restaurant", is_visible=True):
        if q in (r.name + " " + r.name_ar + " " + (r.cuisine or "")).lower():
            out.append({"type": "restaurant", "title": r.name, "sub": r.cuisine, "id": r.id})
        for m in r.menu:
            if q in (m.name + " " + m.name_ar + " " + m.dish_key).lower():
                out.append({"type": "dish", "title": m.name, "sub": f"{r.name} · SAR {m.price:.0f}", "id": r.id, "dish": m.dish_key})
    for p in Product.query.all():
        if q in (p.name + " " + p.name_ar + " " + p.code).lower():
            out.append({"type": "product", "title": p.name, "sub": "Grocery", "code": p.code})
    for h in Provider.query.filter_by(category="hotel", is_visible=True):
        if q in (h.name + " " + (h.area or "")).lower():
            out.append({"type": "hotel", "title": h.name, "sub": h.area})
    for pl in Place.query.all():
        if q in (pl.name + " " + pl.name_ar).lower():
            out.append({"type": "place", "title": pl.name, "sub": "Ride there", "code": pl.code})
    return out[:12]
