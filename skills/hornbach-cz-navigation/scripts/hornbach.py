"""Headless hornbach.cz reader. Prints JSON lines: a summary line, then one line per row.

  hornbach.py search QUERY [--page N] [--pages N|all] [--sort S] [--filter ID=VALUE ...] [--min N] [--max N] [--store ID]
  hornbach.py list URL     [same options as search]
  hornbach.py filters URL  [--store ID]       facets of a listing with their values and counts
  hornbach.py product URL  [--stores prague|all|ID,ID,...]   detail, then stock in each store
  hornbach.py stores                           the Czech stores with their ids

Run: python3 -I hornbach.py ...   (standard library only)
Every page is server-rendered with its data as JSON in the HTML (window.__APOLLO_STATE__ on
listings, window.__ARTICLE_DETAIL_APOLLO_STATE__ on products); the script reads that, and
asks the site's own GraphQL endpoint (POST /frontend/query) for what the HTML lacks: facet
values (searchListing/categoryListing with excludeInactiveFilters false) and stock in every
store at once (marketModal). The store is the hbMarketCookie cookie: stock, the "available
in store" filter and the reserve button all follow it.
"""
import argparse
import html as htmllib
import json
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

BASE = "https://www.hornbach.cz"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36"
PAUSE = 1.2  # seconds between requests
SORTS = {"relevance": "SCORE", "cheapest": "PRICE_ASC", "priciest": "PRICE_DESC", "rating": "RATING_DESC",
         "brand": "BRAND_ASC", "name": "TITLE_ASC"}
# The 10 Czech stores, verified 2026-12-08. Ordered by distance from Praha-Háje (149 00).
STORES = {
    "668": "HORNBACH Čestlice / Praha, Lipová 281, 251 01 Čestlice",
    "660": "HORNBACH Praha - Černý Most, Chlumecká 2398, 198 00 Praha - Černý Most",
    "669": "HORNBACH Praha Velká Chuchle, Strakonická 62, 159 00 Praha - Velká Chuchle",
    "663": "HORNBACH Praha - Řepy, Slánská 2, 163 00 Praha - Řepy",
    "664": "HORNBACH Hradec Králové, Rovná 1697, 500 02 Hradec Králové",
    "666": "HORNBACH Plzeň, U Prazdroje 2750/24, 301 00 Plzeň",
    "661": "HORNBACH Brno, Heršpická 3, 639 00 Brno",
    "665": "HORNBACH Olomouc, Rolsberská 664/10, 779 00 Olomouc - Hodolany",
    "662": "HORNBACH Ostrava, Bílovecká 3, 721 00 Ostrava - Svinov",
    "667": "HORNBACH Ostrava-Vítkovice, Rudná 2978/11, 703 00 Ostrava-Vítkovice",
}
PRAGUE = ["668", "660", "669", "663"]
FILTER_QUERY = """query %s($arg: %s, $filter: FilterInput) {
  %s(%s: $arg, filter: $filter) {
    filterList { filterId filterType title valueList { title value articleCount isChecked } }
  }
}"""
STOCK_QUERY = """query marketModal($input: StoreAndProductInput!) {
  storeAndProduct(input: $input) {
    ... on StoreAndProduct {
      product { ... on Product { offerList { merchantId availabilityText supplementaryText supplementaryTextState } } }
    }
  }
}"""


def gql(operation, query, variables, store=None):
    """The site's own GraphQL endpoint, as its pages call it."""
    headers = {"User-Agent": UA, "Accept": "application/json", "Accept-Language": "cs-CZ,cs;q=0.9",
               "Content-Type": "application/json", "Origin": BASE, "Referer": BASE + "/"}
    if store:
        headers["Cookie"] = f"hbMarketCookie={store}"
    body = json.dumps({"operationName": operation, "variables": variables, "query": query}).encode()
    url = f"{BASE}/frontend/query?fitlocale=cs-CZ&operationName={operation}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=30) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"hornbach: HTTP {e.code} from /frontend/query ({operation})")
    if d.get("errors"):
        sys.exit(f"hornbach: /frontend/query ({operation}) errors: {d['errors'][0].get('message')}")
    return d["data"]


def fetch(url, store=None):
    url = quote(url, safe=":/?&=%+#,")  # URLs pasted with spaces or diacritics
    headers = {"User-Agent": UA, "Accept-Language": "cs-CZ,cs;q=0.9",
               "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
    if store:
        headers["Cookie"] = f"hbMarketCookie={store}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            final, html = r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        sys.exit(f"hornbach: HTTP {e.code} for {url}")
    if "<title>Client Challenge</title>" in html:
        sys.exit(f"hornbach: bot challenge page on {url} - use the browser path (hornbach-browser.js)")
    return final, html


def state(html, var):
    m = re.search(rf"window\.{var}\s*=\s*", html)
    if not m:
        return None
    return json.JSONDecoder().raw_decode(html, m.end())[0]


def deref(st, obj):
    return st.get(obj["__ref"], {}) if isinstance(obj, dict) and "__ref" in obj else obj


def with_params(url, extra):
    """Merge query parameters; list values become repeated keys (f.brand=A&f.brand=B)."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in extra]
    for k, v in extra.items():
        query += [(k, x) for x in v] if isinstance(v, list) else [(k, v)]
    return urlunsplit(parts._replace(query=urlencode(query)))


def listing(html, with_key=False):
    """The searchListing/categoryListing payload of a listing page, and its store name.
    with_key adds the Apollo cache key, which carries the query's arguments as JSON."""
    st = state(html, "__APOLLO_STATE__")
    if not st:
        return (None, None, None, None) if with_key else (None, None, None)
    root = st.get("ROOT_QUERY", {})
    key, payload = next(((k, v) for k, v in root.items() if k.startswith(("searchListing(", "categoryListing("))),
                        (None, None))
    store = deref(st, root.get("store")) or {}
    return (st, payload, store, key) if with_key else (st, payload, store)


def subcategories(html, cat_url):
    """Child categories are only HTML links one level below the category's own path."""
    prefix = re.sub(r"S\d+/$", "", cat_url)
    seen, out = set(), []
    for m in re.finditer(rf'<a\b[^>]*href="({re.escape(prefix)}[^"/]+/S\d+/)"[^>]*>(.*?)</a>', html, re.DOTALL):
        if m.group(1) not in seen:
            seen.add(m.group(1))
            name = " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", m.group(2))).split())
            out.append({"name": name, "url": BASE + m.group(1)})
    return out or None


def price(p):
    return {"price": p["price"], "unit": p.get("unit")} if p else None


def row(it):
    dv, ra = it.get("offerDV") or {}, it.get("offerRA") or {}
    merchant = (dv.get("merchant") or ra.get("merchant") or {})
    dp = it.get("defaultPrice") or {}
    rating = it.get("rating") or {}
    return {
        "name": it.get("title"),
        "brand": (it.get("brand") or {}).get("name"),
        "id": it.get("abstractProductId"),
        "price": dp.get("price"),
        "unit": dp.get("unit"),
        "from": dp.get("prefix") == "od" or None,  # "od 100 Kč": the cheapest of several variants
        "was": (it.get("originalPrice") or {}).get("price"),
        "unit_price": price(it.get("basicPrice")),
        "volume_prices": [{"from": v.get("minimumAmount"), "unit": v.get("minimumUnit"),
                           "price": (v.get("defaultPrice") or {}).get("price")}
                          for v in it.get("volumePriceList") or []] or None,
        "rating": rating.get("averageRating") if rating.get("reviewCount") else None,
        "reviews": rating.get("reviewCount"),
        "online": dv.get("availabilityStatusText"),
        "reserve": ra.get("availabilityStatusText"),  # reserve status in the store, not stock
        "seller": merchant.get("name") if merchant.get("isMarketplaceMerchant") else None,
        "ribbons": [r.get("label") for r in it.get("ribbonList") or []] or None,
        "image": (it.get("mainImage") or {}).get("url"),
        "url": it.get("url"),
    }


def read_pages(url, page, pages, store):
    collected, n, last = [], 0, None
    while True:
        asked = with_params(url, {"page": str(page)}) if page > 1 else url
        final, html = fetch(asked, store)
        url = final  # a search that redirected to a category pages on in the category
        st, payload, store_obj = listing(html)
        if payload is None:
            sys.exit(f"hornbach: no listing on {final} - a search can redirect to an info page; open it")
        if n == 0:
            cat = payload.get("category") or {}
            head = {"page_url": final, "kind": "category" if cat else "search",
                    "category": {"id": cat.get("productCategoryId"), "name": cat.get("name"),
                                 "url": BASE + cat["url"]} if cat else None,
                    "redirected": urlsplit(final).path != urlsplit(asked).path or None,
                    "total": payload.get("articleCount"), "pages": payload.get("pageCount"),
                    "first_page": page, "store": store_obj.get("name"),
                    "subcategories": subcategories(html, cat["url"]) if cat else None,
                    "related_searches": [l.get("name") for l in payload.get("indexedSearchesLinkList") or []] or None}
            print(json.dumps(head, ensure_ascii=False))
            last = payload.get("pageCount")
        items = [deref(st, it) for it in payload.get("itemList") or []]
        collected += [row(it) for it in items if it.get("__typename") == "Product"]
        n += 1
        if (last and page >= last) or (pages != "all" and n >= pages):
            break
        page += 1
        time.sleep(PAUSE)
    return collected


def listing_url(base_url, a):
    extra = {}
    if a.sort:
        extra["sort"] = SORTS[a.sort]
    if a.min is not None or a.max is not None:
        extra["r.price"] = f"{a.min or 0}_{a.max if a.max is not None else 10_000_000}"
    for item in a.filter:
        key, sep, value = item.partition("=")
        if not sep:
            sys.exit(f"hornbach: --filter wants ID=VALUE, got {item!r}")
        extra.setdefault(f"f.{key.removeprefix('f.')}", []).append(value)
    return with_params(base_url, extra) if extra else base_url


def filters(url, store):
    """Facets with their values and counts. The page's own state carries only checked
    values; the same query with excludeInactiveFilters false returns them all."""
    _, html = fetch(url, store)
    _, payload, _, key = listing(html, with_key=True)
    if payload is None:
        sys.exit(f"hornbach: no listing on {url}")
    op, args = key.split("(", 1)
    args = json.loads(args[:-1])
    if op == "searchListing":
        arg_name, arg_type, arg = "searchTerm", "String!", args.get("searchTerm") or args.get("term")
    else:
        arg_name, arg_type, arg = "categoryId", "String!", args["categoryId"]
    flt = {**args.get("filter", {}), "excludeInactiveFilters": False, "pageSize": 1}
    time.sleep(PAUSE)
    data = gql(op, FILTER_QUERY % (op, arg_type, op, arg_name), {"arg": arg, "filter": flt}, store)
    for f in (data.get(op) or {}).get("filterList") or []:
        vals = f.get("valueList") or []
        out = {"param": f"f.{f['filterId']}" if f["filterType"] != "RANGE_VALUE" else f"r.{f['filterId']}",
               "title": f.get("title"), "type": f.get("filterType")}
        if f["filterType"] == "RANGE_VALUE":
            nums = [float(v["value"]) for v in vals if v.get("value")]
            out["range"] = [min(nums), max(nums)] if nums else None
        else:
            out["values"] = [{"value": v.get("value"), "count": v.get("articleCount"), "checked": v.get("isChecked")}
                             for v in vals] or None
        print(json.dumps(out, ensure_ascii=False))


def product_state(url, store):
    final, html = fetch(url, store)
    st = state(html, "__ARTICLE_DETAIL_APOLLO_STATE__")
    if not st:
        sys.exit(f"hornbach: no product data on {final}")
    prod = next((v for k, v in st.items() if k.startswith("Product:")), None)
    shop = next((v for k, v in st.items() if k.startswith("Store:")), {})
    ld = re.search(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.DOTALL)
    return final, st, prod, shop, json.loads(ld.group(1)) if ld else {}


def stock_line(prod, shop):
    ra = prod.get("offerRA") or {}
    loc = ra.get("articleLocation") or {}
    return {"store_id": shop.get("storeId"), "store": shop.get("name"),
            "stock": ra.get("availabilityText") or ra.get("supplementaryText"),
            "in_stock": bool(ra.get("availabilityText")) and ra.get("supplementaryTextState") != "ERROR",
            "reserve": ra.get("canBeAddedToCartText"), "reservable": ra.get("canBeAddedToCart"),
            "pickup": ra.get("deliveryTimeText"),
            "aisle": ", ".join(x for x in (loc.get("areaAisle"), loc.get("rackSection")) if x) or None}


def product(url, stores):
    final, st, prod, shop, ld = product_state(url, stores[0])
    if shop.get("storeId") != stores[0]:
        sys.exit(f"hornbach: asked for store {stores[0]}, got {shop.get('storeId')} - unknown id? see `stores`")
    dv = prod.get("offerDV") or {}
    merchant = dv.get("merchant") or {}
    dp = prod.get("defaultPrice") or {}
    rating = prod.get("rating") or {}
    crumbs = [deref(st, c).get("name") for c in prod.get("breadcrumbList") or []]
    offers = ld.get("offers") or []
    print(json.dumps({
        "name": prod.get("title"),
        "brand": (prod.get("brand") or {}).get("name"),
        "id": prod.get("abstractProductId"),
        "ean": [e.get("code") for e in prod.get("eanList") or []] or None,
        "price": dp.get("price"),
        "unit": dp.get("unit"),
        "was": (prod.get("originalPrice") or {}).get("price"),
        "unit_price": price(prod.get("basicPrice")),
        "volume_prices": [{"from": v.get("minimumAmount"), "unit": v.get("minimumUnit"),
                           "price": (v.get("defaultPrice") or {}).get("price")}
                          for v in prod.get("volumePriceList") or []] or None,
        "rating": rating.get("averageRating") if rating.get("reviewCount") else None,
        "reviews": rating.get("reviewCount"),
        "online": dv.get("canBeAddedToCartText"),
        "online_buyable": dv.get("canBeAddedToCart"),
        "delivery": dv.get("deliveryTimeText"),
        "seller": merchant.get("name"),
        "marketplace": merchant.get("isMarketplaceMerchant"),
        "ld_avail": [o.get("availability", "").rsplit("/", 1)[-1] for o in offers] or None,
        "key_facts": {a["key"]: a["value"] for a in prod.get("primaryAttributeList") or []} or None,
        "attributes": {a["key"]: a["value"] for a in prod.get("attributeList") or []} or None,
        "variants": len(prod.get("variantGroupList") or []) or None,
        "category": [c for c in crumbs if c and c not in {"Úvodní stránka", "Sortiment"}] or None,
        "image": (prod.get("mainImage") or {}).get("url"),
        "url": prod.get("url") or final,
    }, ensure_ascii=False))
    print(json.dumps(stock_line(prod, shop), ensure_ascii=False))
    if len(stores) > 1:
        # every store's stock in one request, as the page's store dialog asks for it
        time.sleep(PAUSE)
        data = gql("marketModal", STOCK_QUERY, {"input": {"abstractProductId": prod.get("abstractProductId")}})
        offers = {o["merchantId"]: o for o in
                  (((data.get("storeAndProduct") or {}).get("product") or {}).get("offerList") or [])}
        for sid in stores[1:]:
            o = offers.get(f"CZ{sid}") or {}
            text = o.get("availabilityText") or o.get("supplementaryText")
            print(json.dumps({"store_id": sid, "store": STORES[sid].split(",")[0], "stock": text,
                              "in_stock": bool(o.get("availabilityText"))
                              and o.get("supplementaryTextState") != "ERROR"}, ensure_ascii=False))


def parse_stores(spec):
    if spec == "prague":
        return PRAGUE
    if spec == "all":
        return list(STORES)
    ids = [s.strip() for s in spec.split(",") if s.strip()]
    unknown = [s for s in ids if s not in STORES]
    if unknown:
        sys.exit(f"hornbach: unknown store id(s) {unknown}; see `hornbach.py stores`")
    return ids


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # piping into head must not traceback
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("search", "list"):
        p = sub.add_parser(name)
        p.add_argument("arg", nargs="+", metavar="QUERY" if name == "search" else "URL")
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--pages", default="1", help="how many pages (72 rows each) to read, or 'all'")
        p.add_argument("--sort", choices=list(SORTS), help="the site's own sort")
        p.add_argument("--filter", action="append", default=[], metavar="ID=VALUE",
                       help="facet id and value, e.g. brand=DeWalt or dsall='dostupné v prodejně'; repeatable")
        p.add_argument("--min", type=int, help="price from, Kč")
        p.add_argument("--max", type=int, help="price to, Kč")
        p.add_argument("--store", choices=list(STORES), help="store id the store columns refer to (default 669)")
    f = sub.add_parser("filters")
    f.add_argument("url")
    f.add_argument("--store", choices=list(STORES))
    pr = sub.add_parser("product")
    pr.add_argument("url")
    pr.add_argument("--stores", default="prague", help="prague (668,660,669,663), all, or ids like 668,660")
    sub.add_parser("stores")
    a = ap.parse_args()
    if a.cmd == "stores":
        for sid, label in STORES.items():
            print(json.dumps({"id": sid, "store": label, "prague": sid in PRAGUE}, ensure_ascii=False))
        return
    if a.cmd == "filters":
        return filters(a.url, a.store)
    if a.cmd == "product":
        return product(a.url, parse_stores(a.stores))
    pages = "all" if a.pages == "all" else int(a.pages)
    base = f"{BASE}/s/{quote(' '.join(a.arg))}" if a.cmd == "search" else " ".join(a.arg)
    found = read_pages(listing_url(base, a), a.page, pages, a.store)
    if not found:
        sys.exit("hornbach: no products - nothing matched (try the term with a space, e.g. 'aku šroubovák')")
    for r in found:
        print(json.dumps({k: v for k, v in r.items() if v is not None}, ensure_ascii=False))


if __name__ == "__main__":
    main()
