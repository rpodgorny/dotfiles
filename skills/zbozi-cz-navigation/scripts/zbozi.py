"""Headless zbozi.cz reader, standard library only. Prints JSON lines.

  zbozi.py search QUERY [--page N] [--sort cheapest|priciest]
  zbozi.py category URL [--q QUERY] [--page N] [--sort cheapest|priciest]
  zbozi.py product URL      every shop's offer, with the Do obchodu link

Run: python3 -I zbozi.py ...
Search and product pages embed their data as Next.js __NEXT_DATA__ JSON.
Category pages do not (their data is null); they load from /api/v2/category-search,
which answers plain HTTP too.
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

BASE = "https://www.zbozi.cz"
# A plain client UA. A Chrome TLS fingerprint gets the Seznam consent wall instead of data.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36",
    "Accept-Language": "cs-CZ,cs;q=0.9",
}
SORTS = {"cheapest": "nejlevnejsi", "priciest": "nejdrazsi"}
API_SORTS = {"cheapest": "asc", "priciest": "desc"}


def next_data(url, attempts=4):
    """Search pages intermittently render with data null; the same URL works on retry."""
    for attempt in range(attempts):
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8")
        m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        if not m:
            sys.exit(f"zbozi: no __NEXT_DATA__ at {url} - consent wall or layout change")
        data = json.loads(m.group(1))["props"]["pageProps"].get("data")
        if data:
            return data
        time.sleep(1.5 * (attempt + 1))
    sys.exit(f"zbozi: page data null {attempts}x at {url} - for a category page use the `category` command")


def czk(hellers):
    return None if hellers is None else hellers // 100


def search(query, page, sort):
    params = {"q": query}
    if sort:
        params["razeni"] = SORTS[sort]
    if page > 1:
        params["strana"] = page
    d = next_data(f"{BASE}/hledani/?{urlencode(params)}")
    paging = d.get("paging") or {}
    print(json.dumps({
        "total": d.get("totalResults"),
        "page": paging.get("currentPage"),
        "pages": paging.get("totalPages"),
        "categories": [{"name": c["displayName"], "url": urljoin(BASE, c["url"])}
                       for c in (d.get("categoryMenu") or {}).get("items", [])],
    }, ensure_ascii=False))
    for r in d["results"]["results"]:
        is_product = r["type"] == "product"
        print(json.dumps({
            "type": r["type"],  # product = compared across shops, offer = a single shop's listing
            "name": r["name"],
            "price_from": czk(r.get("minPrice") if is_product else r.get("price")),
            "price_to": czk(r.get("maxPrice")),
            "shops": r.get("shopCount") if is_product else 1,
            "avail": r.get("availability"),
            "rating": r.get("rating"),
            "params": r.get("parameters") if is_product else None,
            "url": urljoin(BASE, r["url"]) if r.get("url") else None,
        }, ensure_ascii=False))


def category(url, query, page, sort):
    """Category listing through the API the category page itself calls."""
    path = re.sub(r"^https?://[^/]+/", "", url).split("?")[0].strip("/") + "/"
    # search's category links carry ?q=<query>; honour it unless --q overrides
    query = query or (parse_qs(urlsplit(url).query).get("q") or [None])[0]
    params = {"categoryPath": path, "page": page}
    if query:
        params["q"] = query
    if sort:
        params.update(criterion="price", direction=API_SORTS[sort])
    api = f"{BASE}/api/v2/category-search?{urlencode(params)}"
    with urllib.request.urlopen(urllib.request.Request(api, headers=HEADERS), timeout=30) as r:
        d = json.load(r)
    if d.get("status") != 200:
        sys.exit(f"zbozi: category API status {d.get('status')} {d.get('statusMessage')} for {api}")
    docs = d.get("documents") or []
    paging = d.get("paging") or {}
    print(json.dumps({
        "category": (d.get("category") or {}).get("displayName"),
        "page": paging.get("page"),
        # totalDocuments/totalPages grow as you page deeper; keep paging until a page is empty
        "estimated_total": paging.get("totalDocuments"),
        "count": len(docs),
    }, ensure_ascii=False))
    for doc in docs:
        if "product" in doc:
            p = doc["product"]
            row = {"type": "product", "name": p["displayName"], "price_from": czk(p.get("minPrice")),
                   "price_to": czk(p.get("maxPrice")), "shops": p.get("shopCount"),
                   "avail": p.get("availability"), "rating": p.get("rating"),
                   "params": [f'{x["displayName"]}: {x["displayValue"]}' for x in p.get("parameters", [])],
                   "url": urljoin(BASE, p["url"])}
        else:
            o = doc.get("offer") or {}
            row = {"type": "offer", "name": o.get("displayName"), "price_from": czk(o.get("price")),
                   "was": czk(o.get("priceBeforeDiscount")), "shops": 1,
                   "shop": (o.get("shop") or {}).get("displayName"), "avail": o.get("availability"),
                   "url": urljoin(BASE, o["url"]) if o.get("url") else None}
        print(json.dumps(row, ensure_ascii=False))


def product(url):
    d = next_data(url)
    offers = d["offers"]
    params = {p["name"]: ", ".join(v["displayValue"] + (f' {v["unit"]}' if v.get("unit") else "") for v in p["values"])
              for g in d.get("parameterGroups", []) for p in g["parameters"]}
    print(json.dumps({
        "name": d["name"],
        "min": czk(d.get("minPrice")), "median": czk(d.get("medianPrice")), "max": czk(d.get("maxPrice")),
        "shops": offers.get("shopCount"), "offers": offers.get("offersCount"),
        "params": params,
    }, ensure_ascii=False))
    for o in offers["items"]:
        print(json.dumps({
            "shop": o["shop"]["name"],
            "price": czk(o["price"]),
            "delivery_from": czk(o.get("minPriceDelivery")),
            "avail": o.get("availability"),
            "shop_rating": o["shop"].get("ratings"),
            "do_obchodu": urljoin(BASE, o["url"]),
        }, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["search", "category", "product"])
    ap.add_argument("arg", nargs="+")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--sort", choices=list(SORTS))
    ap.add_argument("--q", help="category: narrow the listing to a keyword")
    a = ap.parse_args()
    arg = " ".join(a.arg)
    if a.cmd == "search":
        search(arg, a.page, a.sort)
    elif a.cmd == "category":
        category(arg, a.q, a.page, a.sort)
    else:
        product(arg)


if __name__ == "__main__":
    main()
