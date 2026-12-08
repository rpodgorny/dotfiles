# /// script
# requires-python = ">=3.9"
# dependencies = ["curl_cffi", "beautifulsoup4"]
# ///
"""Headless alza.cz reader. Prints JSON lines.

  alza.py search QUERY [--page N]   keyword search (may land on a category)
  alza.py list URL [--page N]       category listing, any sort URL from `sorts`
  alza.py product URL               product detail: JSON-LD plus the visible stock and warranty

Run: uv run alza.py ...   (or pip install curl_cffi beautifulsoup4, then python3 -I alza.py ...)
Alza sits behind a Cloudflare challenge; curl_cffi's Chrome TLS fingerprint passes it.
"""

import argparse
import json
import re
import sys
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup
from curl_cffi import requests

SESSION = requests.Session(impersonate="chrome")
SESSION.headers["Accept-Language"] = "cs-CZ,cs;q=0.9"


def fetch(url):
    r = SESSION.get(url, timeout=30)
    if r.status_code != 200 or r.headers.get("cf-mitigated"):
        sys.exit(f"alza: HTTP {r.status_code}, cf-mitigated={r.headers.get('cf-mitigated')} for {url}")
    return r.url, BeautifulSoup(r.text, "html.parser")


def czk(text):
    digits = re.sub(r"\D", "", (text or "").split(",")[0])
    return int(digits) if digits else None


def text(el, sel):
    found = el.select_one(sel)
    return " ".join(found.get_text(" ", strip=True).split()) if found else None


def paged(url, page):
    """Alza pages are /path/ID-pN.htm for listings and /search-pN.htm?exps= for search."""
    if page <= 1:
        return url
    return re.sub(r"(/[^/?]*?)(-p\d+)?\.htm", rf"\1-p{page}.htm", url, count=1)


def listing(url):
    final, soup = fetch(url)
    total = text(soup, "#lblNumberItem")
    sorts = {a.get_text(strip=True): urljoin(final, a.get("data-seourl") or a["href"]) for a in soup.select("a.js-sort-item")}
    print(json.dumps({"page_url": final, "total": czk(total), "sorts": sorts}, ensure_ascii=False))
    items = soup.select(".browsingitem")
    for it in items:
        name = it.select_one("a.name")
        print(
            json.dumps(
                {
                    "name": name.get_text(strip=True) if name else None,
                    "code": it.get("data-code"),
                    "price": czk(text(it, ".js-price-box__primary-price__value")),
                    "was": czk(text(it, ".ads-pb__original-price")),
                    "avail": text(it, ".avlVal"),
                    "url": urljoin(final, name["href"]).split("?")[0] if name else None,
                },
                ensure_ascii=False,
            )
        )
    if not items:
        sys.exit("alza: no .browsingitem on the page - layout changed or not a listing")


def first_image(image):
    """JSON-LD `image` is a list of ImageObjects ({"url": …}); a bare string is valid too."""
    first = (image if isinstance(image, list) else [image])[0] if image else None
    return first.get("url") if isinstance(first, dict) else first


def product(url):
    _, soup = fetch(url)
    for script in soup.select('script[type="application/ld+json"]'):
        d = json.loads(script.string)
        if d.get("@type") != "Product":
            continue
        offer = d["offers"]
        spec = {p["priceType"].rsplit("/", 1)[-1]: p["price"] for p in offer.get("priceSpecification", [])}
        rating = d.get("aggregateRating") or {}
        crumbs = [c.get_text(strip=True) for c in soup.select("[class*=breadcrumb] a")]
        crumbs = [c for c in crumbs if c != d["name"]]
        # JSON-LD says InStock even on "Momentálně nedostupné" pages; the visible label is the truth.
        stock = text(soup, ".stcStock.avlVal")
        warranty = soup.find(string=re.compile(r"Záruka \d+ měsíc"))
        print(
            json.dumps(
                {
                    "name": d["name"],
                    "brand": (d.get("brand") or {}).get("name"),
                    "code": d.get("sku"),
                    "mpn": d.get("mpn"),
                    "gtin": d.get("gtin13"),
                    "price": spec.get("SalePrice", offer["price"]),
                    "regular": spec.get("RegularPrice"),
                    "avail": stock,
                    "ld_avail": offer["availability"].rsplit("/", 1)[-1],
                    "warranty_months": int(re.search(r"\d+", warranty)[0]) if warranty else None,
                    "rating": rating.get("ratingValue"),
                    "ratings": rating.get("ratingCount"),
                    "category": crumbs[1:] if crumbs else None,
                    "image": first_image(d.get("image")),
                    "url": offer.get("url", url),
                },
                ensure_ascii=False,
            )
        )
        return
    sys.exit("alza: no Product JSON-LD on the page - throttled after a burst of requests (wait, retry slowly) or not a product page")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["search", "list", "product"])
    ap.add_argument("arg", nargs="+")
    ap.add_argument("--page", type=int, default=1)
    a = ap.parse_args()
    arg = " ".join(a.arg)
    if a.cmd == "search":
        base = "https://www.alza.cz/search.htm" if a.page <= 1 else f"https://www.alza.cz/search-p{a.page}.htm"
        listing(f"{base}?exps={quote(arg)}")
    elif a.cmd == "list":
        listing(paged(arg, a.page))
    else:
        product(arg)


if __name__ == "__main__":
    main()
