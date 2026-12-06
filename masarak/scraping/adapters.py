"""Source adapters. Each adapter knows which URLs belong to its site and how to read them.

HungerStation  restaurant pages  https://hungerstation.com/sa-en/restaurant/<city>/<area>/<id>
               (menu items and prices are in the page itself)
Ninja          grocery           Ninja is mainly an app; its public web pages (if any) are read
               with the same generic product parser. Add the page URLs in Admin → Web scraping.

Neither adapter calls private app APIs or logs in: only public pages that robots.txt allows.
"""
import re

from .parsers import links, parse_page


class Adapter:
    code = None
    kind = None
    url_pattern = r".*"
    listing_link_pattern = r"$^"
    max_discovered = 30

    def accepts(self, url):
        return bool(re.match(self.url_pattern, url or ""))

    def discover(self, client, listing_url):
        html, _ = client.get(listing_url)
        return links(html, listing_url, self.listing_link_pattern)[: self.max_discovered]

    def read(self, client, url):
        html, cached = client.get(url)
        page = parse_page(html)
        return {"url": url, "vendor": self.vendor(page["vendor"]), "items": page["items"], "method": page["method"], "cached": cached}

    def vendor(self, name):
        return name


class HungerStationAdapter(Adapter):
    code = "hungerstation"
    kind = "restaurant"
    url_pattern = r"^https://(www\.)?hungerstation\.com/sa-(en|ar)/restaurant/"
    listing_link_pattern = r"hungerstation\.com/sa-(en|ar)/restaurant/[^/]+/[^/]+/\d+$|hungerstation\.com/sa-(en|ar)/restaurant/[^/]+/[^/]+/[^/]+/\d+$"

    def vendor(self, name):
        # page titles look like "Order from <Restaurant> | HungerStation"
        name = re.sub(r"^(order( online)? from|اطلب من)\s+", "", name or "", flags=re.I)
        return re.sub(r"\s*(delivery|توصيل).*$", "", name, flags=re.I).strip() or "HungerStation restaurant"


class NinjaAdapter(Adapter):
    code = "ninja"
    kind = "grocery"
    url_pattern = r"^https://"          # any page on the host set as the source's base URL (checked by the service)
    listing_link_pattern = r"/(product|products|p)/"

    def vendor(self, name):
        return "Ninja"


ADAPTERS = {a.code: a for a in (HungerStationAdapter(), NinjaAdapter())}
