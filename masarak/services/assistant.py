"""Rule-based assistant (Arabic/English). In GP2 the same tools can be exposed to an LLM via function calling."""
import re

from ..models import Place
from . import catalog

PLACE_WORDS = {
    "kkia": ["airport", "kkia", "مطار"], "diriyah": ["diriyah", "الدرعية", "درعية"], "olaya": ["olaya", "العليا", "kingdom"],
    "kafd": ["kafd", "financial", "المالي"], "rpark": ["riyadh park", "الرياض بارك"], "boulevard": ["boulevard", "بوليفارد"],
    "front": ["front", "واجهة"], "malqa": ["malqa", "الملقا"], "ayu": ["yamamah", "university", "اليمامة", "الجامعة"],
}
DISH_WORDS = {"kabsa": ["kabsa", "كبسة", "كبسه"], "mandi": ["mandi", "مندي"], "burger": ["burger", "برجر", "برقر"],
              "shawarma": ["shawarma", "شاورما"], "jareesh": ["jareesh", "جريش"]}


def reply(user, text):
    ar = bool(re.search(r"[؀-ۿ]", text))
    T = lambda en, a: a if ar else en  # noqa: E731
    q = text.lower()
    home = catalog.home_of(user)
    place = next((c for c, words in PLACE_WORDS.items() if any(w in q for w in words)), None)

    if re.search(r"ride|taxi|car|trip|airport|مشوار|سيارة|تاكسي|توصيل|اروح|أروح|مطار", q):
        to = place if place and place != home.code else "kkia"
        quotes, a, b = catalog.ride_quotes(home.code, to)
        best = quotes[0]
        return {"text": T(f"I compared {len(quotes)} providers from {a.name} to {b.name} ({best['km']} km). The cheapest is {best['provider'].name}.",
                          f"قارنت {len(quotes)} مزودين من {a.name_ar} إلى {b.name_ar} ({best['km']} كم). الأرخص {best['provider'].name}."),
                "list": [{"label": f"{x['provider'].name} · {x['provider'].vehicle_class}", "value": f"SAR {x['price']}"} for x in quotes],
                "actions": [{"label": T(f"Book {best['provider'].name}", "احجز الآن"), "url": f"/ride?from={a.code}&to={b.code}&pick={best['provider'].id}"}]}

    dish = next((d for d, words in DISH_WORDS.items() if any(w in q for w in words)), None)
    if dish or re.search(r"food|eat|hungry|dinner|lunch|restaurant|أكل|اكل|جوعان|عشاء|غداء|مطعم", q):
        if dish:
            offers = catalog.dish_offers(user, dish)[:3]
            if offers:
                o = offers[0]
                return {"text": T(f"Best value for {dish} near you: {o['restaurant'].name}, SAR {o['total']:.0f} delivered in about {o['eta']} min. "
                                  "Live HungerStation prices are on the comparison page.",
                                  f"أفضل قيمة قريبة منك: {o['restaurant'].name_ar} بـ {o['total']:.0f} ر.س خلال {o['eta']} دقيقة تقريباً."),
                        "list": [{"label": f"{x['restaurant'].name} · ★ {x['rating']}", "value": f"SAR {x['total']:.0f}"} for x in offers],
                        "actions": [{"label": T("Compare with HungerStation", "قارن مع هنقرستيشن"), "url": f"/food?dish={dish}"},
                                    {"label": T(f"Open {o['restaurant'].name}", "افتح المطعم"), "url": f"/restaurant/{o['restaurant'].id}"}]}
        recs = catalog.recommended_restaurants(user)
        return {"text": T("These restaurants fit you best right now.", "هذه أنسب المطاعم لك الآن."),
                "list": [{"label": r["restaurant"].name, "value": f"{r['score']}%"} for r in recs],
                "actions": [{"label": T("Open food", "المطاعم"), "url": "/food"}]}

    if re.search(r"hotel|stay|night|room|فندق|اقامة|إقامة|غرفة|ليلة", q):
        rows = catalog.hotels(user, near_code=place)[:3]
        return {"text": T("Top hotels for you:", "أفضل الفنادق لك:"),
                "list": [{"label": f"{h['hotel'].name} · ★ {h['rating']}", "value": f"SAR {h['price']:.0f} / night"} for h in rows],
                "actions": [{"label": T("See hotels", "عرض الفنادق"), "url": "/hotels" + (f"?near={place}" if place else "")}]}

    if re.search(r"grocer|basket|milk|supermarket|ninja|بقالة|سلة|حليب|مقاضي|نينجا", q):
        cmp = catalog.compare_basket(catalog.DEFAULT_BASKET)
        best = cmp["stores"][0]
        return {"text": T(f"For a basic basket the cheapest store is {best['store'].name} at SAR {best['total']:.2f}.",
                          f"لسلة أساسية أرخص متجر {best['store'].name_ar} بـ {best['total']:.2f} ر.س."),
                "list": [{"label": s["store"].name, "value": f"SAR {s['total']:.2f}"} for s in cmp["stores"]],
                "actions": [{"label": T("Open grocery", "افتح البقالة"), "url": "/grocery"}]}

    if re.search(r"wallet|balance|رصيد|محفظة", q) and user.wallet:
        return {"text": T(f"Your wallet balance is SAR {user.wallet.balance:.2f}.", f"رصيد محفظتك {user.wallet.balance:.2f} ر.س."),
                "actions": [{"label": T("Open wallet", "المحفظة"), "url": "/wallet"}]}

    return {"text": T("I can compare rides, food, groceries and hotels and open the right page for you. Try “Cheapest ride to the airport” or “Kabsa near me”.",
                      "أستطيع مقارنة المشاوير والمطاعم والبقالة والفنادق. جرّب «أرخص مشوار للمطار» أو «كبسة قريبة»."),
            "actions": [{"label": T("Cheapest ride to the airport", "أرخص مشوار للمطار"), "say": T("Cheapest ride to the airport", "أرخص مشوار للمطار")},
                        {"label": T("Kabsa near me", "كبسة قريبة"), "say": T("Kabsa near me", "كبسة قريبة")}]}


_ = Place
