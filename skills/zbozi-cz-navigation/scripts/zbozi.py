"""Headless zbozi.cz reader, standard library only. Prints JSON lines.

  zbozi.py search QUERY [--page N] [--pages N|all] [--sort cheapest|priciest]
  zbozi.py category URL [--q QUERY] [--page N] [--pages N|all] [--sort cheapest|priciest]
  zbozi.py product URL      every shop's offer, with the Do obchodu link
  zbozi.py shop ID_OR_URL   a shop's rating, monthly trend, pickup places and firmy.cz link

Run: python3 -I zbozi.py ...
Search and shop pages embed their data as Next.js __NEXT_DATA__ JSON.
Category and product data come from the site's own JSON API under /api/: category pages
embed none, and product pages embed only the top five offers.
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


def api(path, params=None):
    """GET /api/<path>. The API answers HTTP 200 with its own `status` in the body."""
    url = f"{BASE}/api{path}" + (f"?{urlencode(params)}" if params else "")
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
        return json.load(r), url


def next_data(url, attempts=4):
    """Pages intermittently render with data null; the same URL works on retry."""
    for attempt in range(attempts):
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8")
        m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
        if not m:
            sys.exit(f"zbozi: no __NEXT_DATA__ at {url} - consent wall or layout change")
        data = json.loads(m.group(1))["props"]["pageProps"].get("data")
        if data:
            return data
        time.sleep(1.5 * (attempt + 1))
    sys.exit(f"zbozi: page data null {attempts}x at {url} - for a category page use the `category` command")


def czk(hellers):
    """Prices come in hellers; -1 marks a missing price (priceBeforeDiscount, pickup)."""
    return None if hellers is None or hellers < 0 else hellers // 100


def shop_info(s):
    """The shop block carried by category rows and product offers."""
    s = s or {}
    main = (s.get("ratings") or {}).get("main") if isinstance(s.get("ratings"), dict) else None
    rating = (main or {}).get("rating", s.get("rating"))
    return {"shop": s.get("name") or s.get("displayName"), "shop_id": s.get("id"),
            "shop_rating": None if rating in (None, -1) else rating}  # -1 = no rating yet


def param_text(x):
    """Parameters come as {displayName, displayValue, displayAbbreviation}, any of which
    can be missing: {"displayValue": "smrk"}, {"displayName": "s osvětlením"}."""
    value = " ".join(filter(None, [x.get("displayValue"), x.get("displayAbbreviation")]))
    return ": ".join(filter(None, [x.get("displayName"), value]))


def doc_row(doc):
    """One category-search document as an output row."""
    if "product" in doc:
        p = doc["product"]
        return {"type": "product", "name": p["displayName"], "price_from": czk(p.get("minPrice")),
                "price_to": czk(p.get("maxPrice")), "shops": p.get("shopCount"),
                "avail": p.get("availability"), "rating": p.get("rating"), "rating_count": p.get("votes"),
                "params": [param_text(x) for x in p.get("parameters", [])],
                "category_id": p.get("categoryId"),
                "image": p.get("image"), "url": urljoin(BASE, p["url"])}
    o = doc.get("offer") or {}
    return {"type": "offer", "name": o.get("displayName"), "price_from": czk(o.get("price")),
            "was": czk(o.get("priceBeforeDiscount")), "shops": 1,
            **shop_info(o.get("shop")), "avail": o.get("availability"),
            "description": " ".join((o.get("description") or "").split())[:400] or None,
            "category_id": o.get("categoryId"), "image": o.get("image"),
            # /nabidka/ pages are client-rendered and embed no data: read description
            "url": urljoin(BASE, o["url"]) if o.get("url") else None}


def category_page(path, query, page, sort):
    """One page of the category API. Returns (response, url); a category with no hit for
    the query answers status 404, which counts as an empty page."""
    params = {"categoryPath": path, "page": page}
    if query:
        params["q"] = query
    if sort:
        params.update(criterion="price", direction=API_SORTS[sort])
    d, url = api("/v2/category-search", params)
    if d.get("status") not in (200, 404):
        sys.exit(f"zbozi: category API status {d.get('status')} {d.get('statusMessage')} for {url}")
    return d, url


def category(url, query, page, sort):
    """Category listing through the API the category page itself calls.
    Returns the number of documents on the page."""
    path = re.sub(r"^https?://[^/]+/", "", url).split("?")[0].strip("/") + "/"
    # category links copied from the site can carry ?q=<query>; honour it unless --q overrides
    query = query or (parse_qs(urlsplit(url).query).get("q") or [None])[0]
    d, _ = category_page(path, query, page, sort)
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
        print(json.dumps(doc_row(doc), ensure_ascii=False))
    return len(docs)


def search(query, page, sort):
    """One page of /hledani/. Returns (results on the page, page count), or
    (None, category URL) when the query is a category name and zbozi redirects there."""
    params = {"q": query}
    if sort:
        params["razeni"] = SORTS[sort]
    if page > 1:
        params["strana"] = page
    d = next_data(f"{BASE}/hledani/?{urlencode(params)}")
    if d.get("redirectTo"):
        target = urljoin(BASE, d["redirectTo"])
        print(json.dumps({"redirect_to_category": target}, ensure_ascii=False))
        return None, target
    paging = d.get("paging") or {}
    print(json.dumps({
        "total": d.get("totalResults"),
        "page": paging.get("currentPage"),
        "pages": paging.get("totalPages"),
        "categories": [{"name": c["displayName"], "url": urljoin(BASE, c["url"])}
                       for c in (d.get("categoryMenu") or {}).get("items", [])],
    }, ensure_ascii=False))
    results = d["results"]["results"]
    for r in results:
        is_product = r["type"] == "product"
        row = {
            "type": r["type"],  # product = compared across shops, offer = a single shop's listing
            "name": r["name"],
            "price_from": czk(r.get("minPrice") if is_product else r.get("price")),
            "price_to": czk(r.get("maxPrice")),
            "shops": r.get("shopCount") if is_product else 1,
            "avail": r.get("availability"),
            "rating": r.get("rating"),
            "rating_count": r.get("ratingCount"),
            "params": r.get("parameters"),
            "image": r.get("image"),
        }
        if is_product:
            row["url"] = urljoin(BASE, r["url"])
        else:
            # an offer's `url` is an opaque click token, not a path; detailUrl is the offer page
            row.update(shop_info(r.get("shop")))
            row["description"] = " ".join((r.get("description") or "").split())[:400]
            row["url"] = urljoin(BASE, r["detailUrl"]) if r.get("detailUrl") else None
        print(json.dumps(row, ensure_ascii=False))
    return len(results), paging.get("totalPages") or 0


def product_slug(url):
    m = re.search(r"/vyrobek/([^/?#]+)", url)
    return m.group(1) if m else url.strip("/")


PRODUCT_FIELDS = ("displayName,minPrice,medianPrice,maxPrice,shopCount,rating,parameters,"
                  "description,productNo,vendor,category,cheapestOffers")


def product(url):
    """Product detail with every offer. The product page embeds only the top five offers;
    the API with limitCheapOffers=-1 returns all of them, as the page's own
    "show all offers" does."""
    d, api_url = api(f"/v3/product/{product_slug(url)}/",
                     {"filterFields": PRODUCT_FIELDS, "limitCheapOffers": -1})
    if d.get("status") != 200 or "product" not in d:
        sys.exit(f"zbozi: product API status {d.get('status')} {d.get('statusMessage')} for {api_url}")
    p = d["product"]
    cat = p.get("category") or {}
    cat_path = "/".join(x["normalizedName"] for x in cat.get("paths", []))
    offers = sorted((p.get("cheapestOffers") or {}).get("offers") or [], key=lambda o: o["price"])
    print(json.dumps({
        "name": p.get("displayName"),
        "product_no": p.get("productNo"),
        "vendor": (p.get("vendor") or {}).get("displayName"),
        "min": czk(p.get("minPrice")), "median": czk(p.get("medianPrice")), "max": czk(p.get("maxPrice")),
        "rating": p.get("rating"),
        "shops": p.get("shopCount"), "offers": (p.get("cheapestOffers") or {}).get("count"),
        "category": {"name": cat.get("displayName"), "url": f"{BASE}/{cat_path}/" if cat_path else None},
        "params": dict(param_text(x).split(": ", 1) if ": " in param_text(x) else (param_text(x), "ano")
                       for x in p.get("parameters") or []),
        "description": " ".join((p.get("description") or "").split())[:600] or None,
    }, ensure_ascii=False))
    for o in offers:
        print(json.dumps({
            **shop_info(o.get("shop")),
            "price": czk(o["price"]),
            "delivery_from": czk((o.get("delivery") or {}).get("minPrice")),
            "pickup_from": czk((o.get("pickup") or {}).get("minPrice")),
            "avail": o.get("availability"),
            "do_obchodu": urljoin(BASE, o["click"]) if o.get("click") else None,
        }, ensure_ascii=False))


def shop(arg):
    """Shop profile: /obchod/<slug>/<id>/, reachable as /obchod/<id>/."""
    m = re.search(r"(\d+)/?(?:\?.*)?$", arg)
    if not m:
        sys.exit(f"zbozi: no shop id in {arg!r}")
    d = next_data(f"{BASE}/obchod/{m.group(1)}/")["transformedResponse"]
    ratings = d.get("ratings") or {}
    months = (ratings.get("monthlyRating") or {}).get("monthRatings") or []
    print(json.dumps({
        "shop": d.get("name"), "shop_id": d.get("id"),
        "rating": (ratings.get("main") or {}).get("rating"),
        "rating_count": (ratings.get("main") or {}).get("count"),
        "sub_ratings": {k: v.get("rating") for k, v in ratings.items()
                        if isinstance(v, dict) and "rating" in v and k != "main"},
        "recent_months": [{k: v for k, v in mo.items() if k != "startOfMonth"} for mo in months[-6:]],
        "since": time.strftime("%Y-%m", time.gmtime(d["registrationDate"])) if d.get("registrationDate") else None,
        "pickup_places": d.get("pickupPlaces"),  # "Vlastní místa" = the shop's own pickup points
        "own_depots": d.get("depotsCount"),
        "deliveries": d.get("deliveryMethods"),
        "firmy": d.get("urlFirmy"),            # company record: address, opening hours
        "firmy_branches": d.get("urlFirmyPobocky"),
        "url": urljoin(BASE, d.get("recensionUrl") or f"/obchod/{m.group(1)}/"),
    }, ensure_ascii=False))


def pages_to_read(first, pages):
    return 99 - first + 1 if pages == "all" else int(pages)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["search", "category", "product", "shop"])
    ap.add_argument("arg", nargs="+")
    ap.add_argument("--page", type=int, default=1, help="first page to read")
    ap.add_argument("--pages", default="1", help="how many pages to read from --page on, or 'all'")
    ap.add_argument("--sort", choices=list(SORTS))
    ap.add_argument("--q", help="category: narrow the listing to a keyword")
    a = ap.parse_args()
    arg = " ".join(a.arg)
    last = a.page + pages_to_read(a.page, a.pages) - 1
    if a.cmd == "search":
        for page in range(a.page, last + 1):
            count, total_pages = search(arg, page, a.sort)
            if count is None:  # the site sends a category-name query to the bare category
                a.cmd, arg = "category", total_pages
                break
            if not count or page >= total_pages:
                break
            time.sleep(1)
    if a.cmd == "category":
        for page in range(a.page, last + 1):
            # the total is an estimate that grows; only an empty or short page means the end
            if category(arg, a.q, page, a.sort) < 48:
                break
            time.sleep(1)
    elif a.cmd == "shop":
        shop(arg)
    elif a.cmd == "product":
        product(arg)


if __name__ == "__main__":
    main()
