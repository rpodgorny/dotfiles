"""Headless heureka.cz reader. Prints JSON lines.

  heureka.py search QUERY [--page N] [--sort cheapest|priciest|reviews]
  heureka.py product URL      product summary and the shop offers from JSON-LD

Run: uv run --with curl_cffi --with beautifulsoup4 python -I heureka.py ...
Heureka blocks plain HTTP clients (403); curl_cffi's Chrome TLS fingerprint passes.
"""
import argparse
import json
import re
import sys
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup
from curl_cffi import requests

BASE = "https://www.heureka.cz/"
SORTS = {"cheapest": 3, "priciest": 4, "reviews": 6}
SESSION = requests.Session(impersonate="chrome")
SESSION.headers["Accept-Language"] = "cs-CZ,cs;q=0.9"


def fetch(url):
    r = SESSION.get(url, timeout=30)
    if r.status_code != 200:
        sys.exit(f"heureka: HTTP {r.status_code} for {url}")
    return BeautifulSoup(r.text, "html.parser")


def by_class(el, tag, pattern):
    """Heureka ships two card layouts with hashed CSS-module class names:
    Product-module_c-product__title__13-9-0__XXXX and
    ProductCardV2-module_c-product-card__title__13-9-0__XXXX. Match the stable middle."""
    return el.find(tag, class_=re.compile(pattern)) if el else None


def first_czk(text):
    """'od 263 Kč' -> 263, '2 879 – 4 008 Kč' -> 2879."""
    m = re.search(r"\d[\d\s ]*", (text or "").split("–")[0])
    return int(re.sub(r"\D", "", m.group(0))) if m else None


def search(query, page, sort):
    params = {"h[fraze]": query}
    if sort:
        params["o"] = SORTS[sort]
    if page > 1:
        params["f"] = page
    soup = fetch(f"{BASE}?{urlencode(params)}")
    pages = [int(a["href"].split("f=")[1].split("&")[0]) for a in soup.select('a[href*="?f="]')
             if re.search(r"[?&]f=\d+", a["href"])]
    print(json.dumps({"page": page, "pages": max(pages, default=page)}, ensure_ascii=False))
    items = soup.select("li.c-product-list__item")
    parsed = 0
    for it in items:
        title = by_class(it, "h3", r"c-product(-card)?__title")
        if not title:
            continue  # banners and ads share the list
        price = by_class(it, ["div", "span"], r"c-product(-card)?__price__\d")
        shops = by_class(it, ["a", "span"], r"(^c-product__shops$|c-product-card__shops__)")
        link = title.find("a") or (shops.find("a") if shops and shops.name != "a" else shops)
        parsed += 1
        print(json.dumps({
            "name": title.get_text(" ", strip=True),
            "price_from": first_czk(price.get_text(" ") if price else None),
            "price_text": price.get_text(" ", strip=True) if price else None,
            "shops": shops.get_text(" ", strip=True) if shops else None,
            "url": urljoin(BASE, link["href"]) if link and link.get("href") else None,
        }, ensure_ascii=False))
    if not parsed:
        sys.exit(f"heureka: {len(items)} list items but no product cards parsed - layout changed?")


def offers(soup):
    """Offer rows from the page, not JSON-LD: the JSON-LD list leaves out the
    'Koupit přes Heureku' offer, which is often the cheapest."""
    rows = soup.select('[data-testid="Offer List Container"] > section')
    for row in rows:
        logo = row.select_one('[data-testid="Offer Shop Logo Exit"]')
        exit_link = row.select_one('[data-testid="Offer Exit Button"]')
        price = row.select_one(".c-offer__price")
        delivery = row.select_one(".c-offer__price-desc")
        text = row.get_text(" ", strip=True)
        avail = re.search(r"Skladem|Do \d+ dnů|Na objednávku|Do týdne|Více než týden", text)
        print(json.dumps({
            "shop": logo.get("aria-label", "").removeprefix("Do obchodu ").strip() if logo else None,
            "price": first_czk(price.get_text(" ") if price else None),
            "delivery": delivery.get_text(" ", strip=True) if delivery else None,
            "avail": avail.group(0) if avail else None,
            "via_heureka": "Koupit přes Heureku" in text,
            "do_obchodu": urljoin(BASE, exit_link["href"]) if exit_link and exit_link.get("href") else None,
        }, ensure_ascii=False))
    if not rows:
        print(json.dumps({"warning": "no offer rows found; layout changed?"}))


def product(url):
    soup = fetch(url)
    for script in soup.select('script[type="application/ld+json"]'):
        d = json.loads(script.string)
        for node in d.get("@graph", [d]):
            if node.get("@type") != "Product":
                continue
            agg = node.get("offers") or {}
            rating = node.get("aggregateRating") or {}
            print(json.dumps({
                "name": node["name"],
                "brand": node.get("brand"),
                "category": node.get("category"),
                "low": float(agg["lowPrice"]) if agg.get("lowPrice") else None,
                "high": float(agg["highPrice"]) if agg.get("highPrice") else None,
                "offer_count": agg.get("offerCount"),
                "rating_pct": rating.get("ratingValue"),
                "ratings": rating.get("ratingCount"),
                "params": {p["name"]: p["value"] for p in node.get("additionalProperty", [])},
            }, ensure_ascii=False))
            offers(soup)
            return
    sys.exit("heureka: no Product JSON-LD on the page")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["search", "product"])
    ap.add_argument("arg", nargs="+")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--sort", choices=list(SORTS))
    a = ap.parse_args()
    arg = " ".join(a.arg)
    if a.cmd == "search":
        search(arg, a.page, a.sort)
    else:
        product(arg)


if __name__ == "__main__":
    main()
