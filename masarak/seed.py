"""Demo data (sample prices for the prototype). Run: flask --app run seed"""
import random
from datetime import timedelta
from decimal import Decimal

from .models import (MenuItem, Order, OrderItem, OrderStatus, Payment, PaymentMethod, Place, Product, Provider,
                     RecommendationModel, RecommendationWeights, ScrapeSource, StorePrice, TIMELINES, User, UserPreference,
                     Wallet, WalletTxn, db, now)

PLACES = [
    ("ayu", "Al Yamamah University", "جامعة اليمامة", 24.8618, 46.6043), ("kkia", "King Khalid International Airport", "مطار الملك خالد الدولي", 24.9576, 46.6988),
    ("olaya", "Al Olaya (Kingdom Centre)", "العليا (برج المملكة)", 24.7114, 46.6744), ("kafd", "King Abdullah Financial District", "مركز الملك عبدالله المالي", 24.7643, 46.6408),
    ("rpark", "Riyadh Park Mall", "الرياض بارك", 24.7563, 46.6297), ("boulevard", "Boulevard City", "بوليفارد سيتي", 24.7686, 46.6015),
    ("diriyah", "Diriyah (At-Turaif)", "الدرعية (الطريف)", 24.7336, 46.5753), ("front", "Riyadh Front", "واجهة الرياض", 24.8336, 46.7270),
    ("malqa", "Al Malqa", "الملقا", 24.8105, 46.6213),
]
RESTAURANTS = [
    ("najd", "Najd Grill House", "بيت نجد للمشويات", "Saudi", ["saudi", "grill"], 4.7, 1240, 24.7165, 46.6702, 7, 18, "#E9D6B8", [
        ("kabsa", "Chicken kabsa", "كبسة دجاج", "Half chicken, spiced rice, salad", "Rice dishes", 34),
        ("mandi", "Lamb mandi", "مندي لحم", "Slow-cooked lamb, mandi rice", "Rice dishes", 58),
        ("grill", "Mixed grill platter", "مشاوي مشكلة", "Shish tawook, kofta, lamb chops", "Grills", 72),
        ("shawarma", "Chicken shawarma plate", "صحن شاورما دجاج", "With garlic sauce and fries", "Grills", 24),
        ("drink", "Fresh laban", "لبن طازج", "500 ml", "Drinks", 6)]),
    ("mandi", "Bayt Al Mandi", "بيت المندي", "Yemeni", ["saudi", "rice"], 4.4, 860, 24.7290, 46.6550, 0, 25, "#E6C9A8", [
        ("kabsa", "Chicken kabsa", "كبسة دجاج", "Quarter chicken, rice, daqoos", "Rice dishes", 39),
        ("mandi", "Chicken mandi", "مندي دجاج", "Half chicken, smoked rice", "Rice dishes", 36),
        ("mandi", "Lamb mandi", "مندي لحم", "Tender lamb, mandi rice", "Rice dishes", 62),
        ("drink", "Red tea pot", "براد شاي أحمر", "Serves two", "Drinks", 8)]),
    ("diwan", "Al Diwan Kitchen", "مطبخ الديوان", "Saudi", ["saudi", "family"], 4.8, 2100, 24.7430, 46.6380, 12, 22, "#D9C3A0", [
        ("kabsa", "Chicken kabsa", "كبسة دجاج", "Family recipe, saffron rice", "Rice dishes", 36),
        ("jareesh", "Jareesh", "جريش", "Cracked wheat with chicken", "Traditional", 28),
        ("margoog", "Margoog", "مرقوق", "Vegetable and lamb stew", "Traditional", 42),
        ("dessert", "Kunafa", "كنافة", "With cream", "Desserts", 22)]),
    ("rice", "Riyadh Rice Co.", "شركة رز الرياض", "Saudi", ["saudi", "budget"], 4.1, 430, 24.7080, 46.6820, 9, 14, "#EAD9C1", [
        ("kabsa", "Chicken kabsa", "كبسة دجاج", "Quick lunch portion", "Rice dishes", 31),
        ("mandi", "Chicken mandi", "مندي دجاج", "Quarter chicken", "Rice dishes", 29),
        ("drink", "Soft drink", "مشروب غازي", "330 ml", "Drinks", 4)]),
    ("burger", "Olaya Burger Lab", "مختبر برجر العليا", "Burgers", ["burger", "fast"], 4.5, 1580, 24.6990, 46.6860, 8, 15, "#E7C6B6", [
        ("burger", "Classic smash burger", "سماش برجر كلاسيك", "Double patty, cheese", "Burgers", 32),
        ("burger", "Spicy chicken burger", "برجر دجاج حار", "Crispy chicken, jalapeño", "Burgers", 28),
        ("fries", "Truffle fries", "بطاطس بالترافل", "Parmesan, herbs", "Sides", 16),
        ("drink", "Lemon mint", "ليمون بالنعناع", "Fresh", "Drinks", 14)]),
    ("shawarma", "Shawarma Corner", "ركن الشاورما", "Levantine", ["shawarma", "budget", "fast"], 4.3, 3020, 24.7560, 46.6320, 5, 10, "#E2D2A8", [
        ("shawarma", "Chicken shawarma wrap", "ساندويتش شاورما دجاج", "Garlic, pickles", "Wraps", 12),
        ("shawarma", "Chicken shawarma plate", "صحن شاورما دجاج", "Rice or fries", "Plates", 22),
        ("falafel", "Falafel wrap", "ساندويتش فلافل", "Tahini, vegetables", "Wraps", 8)]),
]
STORES = [("panda", "Panda", "بنده", 10, 50), ("danube", "Danube", "الدانوب", 12, 60), ("tamimi", "Tamimi", "التميمي", 15, 75)]
PRODUCTS = [
    ("milk", "Fresh milk 2 L", "حليب طازج ٢ لتر", "2 L", (11.5, 11.9, 12.5)), ("rice", "Basmati rice 5 kg", "أرز بسمتي ٥ كجم", "5 kg", (29.9, 32.5, 33.0)),
    ("eggs", "Eggs, 30 pack", "بيض ٣٠ حبة", "30", (13.5, 13.2, 14.2)), ("bread", "Arabic bread", "خبز عربي", "pack", (2.0, 3.0, 3.0)),
    ("water", "Water 12 × 330 ml", "مياه ١٢ × ٣٣٠ مل", "12", (4.4, 6.2, 6.5)), ("chicken", "Fresh chicken 1 kg", "دجاج طازج ١ كجم", "1 kg", (19.5, 18.9, 21.0)),
    ("dates", "Sukkari dates 1 kg", "تمر سكري ١ كجم", "1 kg", (32.0, 29.5, 34.0)), ("laban", "Laban 2 L", "لبن ٢ لتر", "2 L", (9.5, 9.0, 10.5)),
    ("oil", "Sunflower oil 1.5 L", "زيت دوار الشمس ١٫٥ لتر", "1.5 L", (17.0, 18.5, 18.0)), ("tomato", "Tomatoes 1 kg", "طماطم ١ كجم", "1 kg", (5.5, 6.0, 7.0)),
    ("coffee", "Arabic coffee 500 g", "قهوة عربية ٥٠٠ جم", "500 g", (38.0, 36.5, 41.0)), ("tea", "Black tea 100 bags", "شاي ١٠٠ كيس", "100", (14.0, 15.5, 14.5)),
]
RIDES = [("sahm", "Sahm Ride", "سهم", "Economy", 8, 1.65, 0.25, 4, 4.8), ("cabs", "Riyadh Cabs", "تاكسي الرياض", "Taxi", 10, 1.75, 0.30, 2, 4.3),
         ("go", "Masarak Go", "مسارك جو", "Comfort", 12, 2.10, 0.35, 7, 4.9)]
HOTELS = [
    ("olaya-suites", "Olaya Suites", "أجنحة العليا", "Al Olaya", 24.7120, 46.6760, 4.5, 420, True, False, "#C9D8E6"),
    ("diriyah-inn", "Diriyah Gate Inn", "نزل بوابة الدرعية", "Diriyah", 24.7360, 46.5790, 4.6, 510, False, True, "#D8CFE3"),
    ("kfr-hotel", "King Fahd Road Hotel", "فندق طريق الملك فهد", "Al Malqa", 24.8100, 46.6230, 4.2, 310, True, True, "#CFE0D8"),
    ("kafd-tower", "KAFD Tower Residences", "مساكن برج المالي", "KAFD", 24.7650, 46.6420, 4.7, 690, True, True, "#D6DCE8"),
    ("airport-stay", "Airport Stay Riyadh", "إقامة المطار", "Near KKIA", 24.9420, 46.7010, 4.0, 260, True, False, "#E3DCCB"),
    ("front-hotel", "Riyadh Front Hotel", "فندق واجهة الرياض", "Riyadh Front", 24.8340, 46.7250, 4.4, 380, False, True, "#DCD3C4"),
]
USERS = [
    ("Sara Alharbi", "sara@example.com", "+966500000001", "customer", "active"), ("Fahad Almutairi", "fahad@example.com", "+966500000002", "customer", "active"),
    ("Noura Alqahtani", "noura@example.com", "+966500000003", "customer", "suspended"), ("Omar Alshehri", "omar@example.com", "+966500000004", "customer", "active"),
    ("Lama Aldosari", "lama@example.com", "+966500000005", "customer", "active"), ("Khalid Alanazi", "khalid@example.com", "+966500000006", "customer", "active"),
    ("Reem Alzahrani", "reem@example.com", "+966500000007", "customer", "active"), ("Yousef Alghamdi", "yousef@example.com", "+966500000008", "customer", "active"),
    ("Operations admin", "ops@masarak.sa", "+966110000200", "admin", "active"), ("Platform admin", "admin@masarak.sa", "+966110000201", "admin", "active"),
]


def seed(orders=True):
    if User.query.first():
        raise SystemExit("The database already has data. Run 'flask init-db --drop' first.")
    places = {}
    for code, n, ar, lat, lng in PLACES:
        places[code] = Place(code=code, name=n, name_ar=ar, lat=lat, lng=lng)
        db.session.add(places[code])
    for code, n, ar, cuisine, tags, rating, reviews, lat, lng, fee, prep, tint, menu in RESTAURANTS:
        r = Provider(code=code, category="restaurant", name=n, name_ar=ar, source="openstreetmap", cuisine=cuisine, tags=tags, rating=rating,
                     review_count=reviews, lat=lat, lng=lng, delivery_fee=fee, prep_minutes=prep, tint=tint)
        for dish, mn, mar, desc, cat, price in menu:
            r.menu.append(MenuItem(dish_key=dish, name=mn, name_ar=mar, description=desc, category=cat, price=price))
        db.session.add(r)
    stores = []
    for code, n, ar, fee, mn in STORES:
        s = Provider(code=code, category="grocery_store", name=n, name_ar=ar, source="scraped", delivery_fee=fee, min_order=mn)
        stores.append(s)
        db.session.add(s)
    db.session.flush()
    today3 = now().replace(hour=0, minute=0, second=0, microsecond=0)
    for code, n, ar, unit, prices in PRODUCTS:
        p = Product(code=code, name=n, name_ar=ar, unit=unit)
        db.session.add(p)
        db.session.flush()
        for s, price in zip(stores, prices):
            db.session.add(StorePrice(product_id=p.id, store_id=s.id, price=price, scraped_at=today3))
    for code, n, ar, cls, base, km, mi, eta, rating in RIDES:
        db.session.add(Provider(code=code, category="ride", name=n, name_ar=ar, source="simulated_api", vehicle_class=cls, base_fare=base,
                                per_km=km, per_minute=mi, eta_minutes=eta, rating=rating))
    for code, n, ar, area, lat, lng, rating, price, fc, bf, tint in HOTELS:
        db.session.add(Provider(code=code, category="hotel", name=n, name_ar=ar, source="scraped", area=area, lat=lat, lng=lng,
                                rating=rating, price_night=price, free_cancellation=fc, breakfast=bf, tint=tint))
    for n, email, phone, role, status in USERS:
        u = User(full_name=n, email=email, phone=phone, role=role, status=status, phone_verified=True)
        u.set_password("admin123" if role == "admin" else "masarak123")
        u.prefs = UserPreference(cuisines=["burger", "fast"] if email in ("omar@example.com", "yousef@example.com") else ["saudi"],
                                 budget="mid", home=places["olaya"])
        if role == "customer":
            u.wallet = Wallet(balance=0)
        db.session.add(u)
    db.session.flush()
    for u in User.query.filter_by(role="customer"):
        db.session.add(PaymentMethod(user_id=u.id, type="mada", gateway_token=f"tok_sbx_{u.id}m", last4="4821", is_default=True))
        db.session.add(PaymentMethod(user_id=u.id, type="visa", gateway_token=f"tok_sbx_{u.id}v", last4="0193"))
        u.wallet.balance = Decimal("216.50")
        db.session.add(WalletTxn(user_id=u.id, type="promotion", amount=16.5, balance_after=16.5, description="Welcome credit", created_at=now() - timedelta(days=15)))
        db.session.add(WalletTxn(user_id=u.id, type="topup", amount=200, balance_after=216.5, description="Wallet top-up · Visa •••• 0193", created_at=now() - timedelta(days=14)))

    db.session.add(RecommendationWeights(w_location=0.30, w_price=0.25, w_preference=0.25, w_rating=0.20, is_active=True))
    for code, name, live in (("v1", "Weighted score (GP1 baseline)", False), ("v2", "Content-based filtering", False),
                             ("v3", "Collaborative filtering (implicit feedback)", True)):
        db.session.add(RecommendationModel(code=code, name=name, is_live=live))

    db.session.add(ScrapeSource(
        code="hungerstation", name="HungerStation", kind="restaurant", base_url="https://hungerstation.com",
        urls=["https://hungerstation.com/sa-en/restaurant/riyadh/ghadir/174175",
              "https://hungerstation.com/sa-en/restaurant/riyadh/faiha/151157",
              "https://hungerstation.com/sa-en/restaurant/indian-food/riyadh/laban/154506"],
        listing_urls=[], terms_reviewed=False, enabled=False,
        notes="Public restaurant pages only. Check HungerStation's terms of use before enabling; robots.txt is obeyed automatically."))
    db.session.add(ScrapeSource(
        code="ninja", name="Ninja", kind="grocery", base_url="https://ananinja.com", urls=[], listing_urls=[], terms_reviewed=False, enabled=False,
        notes="Ninja sells mainly through its mobile app. Add public product or category page URLs here if Ninja publishes them, "
              "and confirm the domain. Private app APIs are not used."))
    db.session.commit()
    if orders:
        _orders(places)


def _orders(places):
    rnd = random.Random(2026)
    customers = User.query.filter_by(role="customer").all()
    restaurants = Provider.query.filter_by(category="restaurant").all()
    stores = Provider.query.filter(Provider.category == "grocery_store").all()
    rides = Provider.query.filter_by(category="ride").all()
    hotels = Provider.query.filter_by(category="hotel").all()
    place_list = list(places.values())
    start = now().replace(hour=0, minute=0, second=0, microsecond=0)
    n = 0
    for day in range(13, -1, -1):
        for _ in range(14 + round((13 - day) * 0.9 + rnd.random() * 8)):
            x, y = rnd.random(), rnd.random()
            service = "food" if x < 0.42 else "ride" if x < 0.73 else "grocery" if x < 0.92 else "hotel"
            u = rnd.choice(customers)
            at = min(start - timedelta(days=day) + timedelta(hours=8 + rnd.random() * 14), now() - timedelta(minutes=10))
            meta, items, fee, svc = {}, [], Decimal(0), Decimal(0)
            if service == "food":
                p = rnd.choice(restaurants)
                fee, svc = Decimal(p.delivery_fee), Decimal(2)
                for m in rnd.sample(p.menu, min(len(p.menu), rnd.randint(1, 3))):
                    items.append((m.name, rnd.randint(1, 2), m.price))
            elif service == "grocery":
                p = rnd.choice(stores)
                fee, svc = Decimal(p.delivery_fee), Decimal(2)
                for sp in rnd.sample(StorePrice.query.filter_by(store_id=p.id).all(), rnd.randint(3, 7)):
                    items.append((sp.product.name, rnd.randint(1, 3), sp.price))
            elif service == "ride":
                p = rnd.choice(rides)
                a, b = rnd.sample(place_list, 2)
                from .services.catalog import km_between
                km = km_between(a.lat, a.lng, b.lat, b.lng) * 1.3
                price = round(float(p.base_fare) + float(p.per_km) * km + float(p.per_minute) * (km / 40 * 60 + 3))
                items.append((f"{p.name} · {p.vehicle_class}", 1, Decimal(price)))
                meta = {"from": a.code, "to": b.code, "km": round(km, 1), "driver": {"name": "Abdullah K.", "car": "Toyota Camry · White", "plate": "ABC 1234", "rating": 4.8}}
            else:
                p = rnd.choice(hotels)
                nights = rnd.randint(1, 3)
                ci = (at + timedelta(days=3)).date()
                items.append((f"{p.name} · {nights} nights", nights, p.price_night))
                meta = {"check_in": ci.isoformat(), "check_out": (ci + timedelta(days=nights)).isoformat(), "nights": nights, "guests": 2}
            subtotal = sum(Decimal(str(pr)) * q for _, q, pr in items)
            final = TIMELINES[service][-1][0]
            status = "failed" if y < 0.025 else "refunded" if y < 0.04 else "cancelled" if y < 0.06 else final
            n += 1
            o = Order(number=f"MS-{20400 + n}", user_id=u.id, provider_id=p.id, service=service, status=status, subtotal=subtotal,
                      delivery_fee=fee, service_fee=svc, total=subtotal + fee + svc, meta=meta, created_at=at,
                      address_place_id=places["olaya"].id if service in ("food", "grocery") else None)
            for desc, q, pr in items:
                o.items.append(OrderItem(description=desc, quantity=q, unit_price=pr))
            o.history.append(OrderStatus(status=TIMELINES[service][0][0], changed_at=at))
            if status != TIMELINES[service][0][0]:
                o.history.append(OrderStatus(status=status, changed_at=at + timedelta(minutes=25)))
            method = rnd.choice(["mada", "mada", "visa", "apple_pay"])
            o.payments.append(Payment(reference=f"pay_seed_{n}", user_id=u.id, purpose="order", method=method,
                                      method_label={"mada": "mada •••• 4821", "visa": "Visa •••• 0193", "apple_pay": "Apple Pay"}[method],
                                      amount=o.total, status={"failed": "failed", "refunded": "refunded", "cancelled": "refunded"}.get(status, "approved"),
                                      three_ds=method != "apple_pay", gateway_txn_id=f"txn_sbx_{rnd.randint(10**7, 10**8)}", created_at=at,
                                      failure_reason="Bank rejected the one-time password" if status == "failed" else None))
            db.session.add(o)
    db.session.commit()
