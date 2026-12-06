"""Scraper tests with saved HTML samples (no network)."""
import json
from decimal import Decimal

from masarak.scraping.matcher import dish_of, match_product, matches_query
from masarak.scraping.parsers import find_prices, parse_page

MENU_TEXT = """
<html><head><title>Order from Green Bite | HungerStation</title><meta property="og:title" content="Green Bite - HungerStation"></head>
<body><h1>Green Bite</h1>
<section><h2>Sandwiches</h2>
  <div class="item"><h3>Classic tuna sandwich</h3><p>With beverage and cookie</p><span>25.0 SR</span></div>
  <div class="item"><h3>Halloumi pesto sandwich</h3><p>With beverage</p><span>29.0 SR</span></div>
</section>
<section><h2>Rice</h2><div class="item"><h3>Chicken Kabsa</h3><span>SAR 34</span></div>
<div class="item"><h3>كبسة لحم</h3><span>٤٥ ر.س</span></div></section>
</body></html>"""

NEXT_DATA = {"props": {"pageProps": {"restaurant": {"name": "Najd Corner", "menu": [
    {"name": "Rice dishes", "items": [{"id": 1, "name": "Chicken Mandi", "price": 36.5}, {"id": 2, "name": "Lamb Kabsa", "price": {"amount": "58.00"}}]}]}}}}

JSON_LD = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
    {"@type": "Product", "name": "Almarai Fresh Milk Full Fat 2L", "offers": {"@type": "Offer", "price": "11.95", "priceCurrency": "SAR"}},
    {"@type": "Product", "name": "Basmati Rice 5 kg", "offers": [{"price": 31.5}]}]}


def test_prices_in_text():
    assert find_prices("25.0 SR") == [Decimal("25.00")]
    assert find_prices("SAR 34") == [Decimal("34.00")]
    assert find_prices("٤٥ ر.س") == [Decimal("45.00")]


def test_text_parser_reads_hungerstation_style_menu():
    page = parse_page(MENU_TEXT)
    assert page["method"] == "text"
    assert page["vendor"] == "Green Bite"
    names = {i["name"]: i["price"] for i in page["items"]}
    assert names["Classic tuna sandwich"] == Decimal("25.00")
    assert names["Chicken Kabsa"] == Decimal("34.00")
    assert names["كبسة لحم"] == Decimal("45.00")


def test_embedded_json_parser():
    html = '<html><body><script id="__NEXT_DATA__" type="application/json">' + json.dumps(NEXT_DATA) + "</script></body></html>"
    page = parse_page(html)
    assert page["method"] == "embedded_json"
    rows = {i["name"]: (i["price"], i["category"]) for i in page["items"]}
    assert rows["Chicken Mandi"] == (Decimal("36.50"), "Rice dishes")
    assert rows["Lamb Kabsa"][0] == Decimal("58.00")


def test_json_ld_parser():
    html = '<html><body><script type="application/ld+json">' + json.dumps(JSON_LD) + "</script></body></html>"
    page = parse_page(html)
    assert page["method"] == "json_ld"
    assert {i["name"] for i in page["items"]} == {"Almarai Fresh Milk Full Fat 2L", "Basmati Rice 5 kg"}


def test_dish_and_query_matching():
    assert dish_of("Chicken Kabsa with salad") == "kabsa"
    assert dish_of("كبسة لحم") == "kabsa"
    assert matches_query("مندي دجاج", "mandi")
    assert not matches_query("Truffle fries", "kabsa")


class P:
    def __init__(self, id, name, unit):
        self.id, self.name, self.unit = id, name, unit


def test_product_matching_thresholds():
    products = [P(1, "Fresh milk 2 L", "2 L"), P(2, "Basmati rice 5 kg", "5 kg"), P(3, "Black tea 100 bags", "100")]
    p, score, status = match_product("Almarai Fresh Milk Full Fat 2L", products)
    assert p.id == 1 and status in ("auto", "pending")
    p, score, status = match_product("Basmati Rice 5kg", products)
    assert p.id == 2 and status == "auto"
    _, _, status = match_product("Dish soap lemon 750ml", products)
    assert status == "none"
