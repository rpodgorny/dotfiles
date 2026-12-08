"""Headless bauhaus.cz reader. Prints JSON lines: a summary line, then one line per row.

  bauhaus.py search QUERY [--sort cheapest|priciest|newest] [--brand NAME ...] [--min N] [--max N]
                          [--store STORE] [--page N] [--pages N|all]
  bauhaus.py list URL [--brand NAME ...] [--filter CODE=VALUE ...] [--min N] [--max N]
                      [--sort cheapest|priciest|newest] [--store STORE] [--page N] [--pages N|all]
  bauhaus.py filters URL          a category's facets: code, label, values with counts
  bauhaus.py product URL|SKU [--store STORE]
  bauhaus.py stores               the store list, live, with warehouse codes

STORE is a slug (cestlice), a warehouse code (884) or part of the name (Pankrác).

Run: python3 -I bauhaus.py ...   (standard library only)
Everything here is the site's own frontend APIs over plain HTTP: search is Prefixbox
(api.prefixbox.com, the key comes from the site's Prefixbox integration script), listings
and product detail are the Vue Storefront catalog (/api/catalog, Elasticsearch behind a
proxy), store stock and ratings are /api/ext/... Paging, sort and filters go in the catalog's
POST body. The site's own /serp?q= page is client-rendered from the same Prefixbox API.
"""
import argparse
import gzip
import json
import re
import signal
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

BASE = "https://www.bauhaus.cz"
CATALOG = f"{BASE}/api/catalog/vue_storefront_catalog"
STOCK_ONE = f"{BASE}/api/ext/vaimo-storelocator/stocks-api/indice/vue_storefront_catalog/sku/"
STOCK_MANY = f"{BASE}/api/ext/vaimo-storelocator/stocks-api/indice/vue_storefront_catalog/stocksBySkus"
RATINGS = f"{BASE}/api/ext/vaimo-reviews/reviews/getRatings/product_ids/"
# __INITIAL_STATE__.config.prefixbox.website on any page; the script behind it holds the key.
PREFIXBOX_SITE = "0df5d477-5bb5-4d6b-b27a-e861d8522dca"
PREFIXBOX_SEARCH = "https://api.prefixbox.com/search/results/"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36"
SEARCH_PAGE = 100   # Prefixbox takes top=100; the site itself asks for 52
LIST_PAGE = 50      # what the category page loads per scroll step

# Warehouse code -> (slug, name). `stores` prints the live list and flags drift from this table.
STORES = {
    "884": ("cestlice", "Čestlice"),
    "883": ("prahapankrac", "Praha 4, Pankrác"),
    "882": ("prahachabry", "Praha 8, Dolní Chabry"),
    "391": ("trmice", "Trmice, Ústí nad Labem"),
    "889": ("plzen", "Plzeň"),
    "886": ("liberec", "Liberec"),
    "887": ("ceskebudejovice", "České Budějovice"),
    "888": ("brnoivanovice", "Brno Ivanovice"),
    "885": ("brnoherspicka", "Brno (Heršpická)"),
}
LABELS = {  # product `labels` -> the badge the page shows
    "sell_off": "Doprodej", "free_shipping": "Doprava zdarma", "only_online": "Pouze online",
    "warranty": "BAUHAUS záruka", "qty_discount": "Množstevní sleva", "new": "Novinka",
    "sale": "Z aktuálního letáku",
}
SORTS = {  # --sort -> (Prefixbox orderby, catalog sort)
    "cheapest": ("price asc", [{"final_price": "asc"}]),
    "priciest": ("price desc", [{"final_price": "desc"}]),
    "newest": ("updatedAt desc", [{"updated_at": "desc"}]),
}
VAT = 1.21  # catalog prices are stored without VAT; tax class 11 is 21 %
FIELDS = ["sku", "name", "url_path", "image", "manufacturer", "price", "final_price", "special_price",
          "regular_price", "tax_class_id", "history_min_price", "tier_prices", "labels", "stock",
          "produktklammerung", "prepocetceny", "prepoctenacena", "prepoctenemnozstvi",
          "jednotkaprepoctu", "category_tree", "ospres", "zaruka", "ean", "usp1", "usp2", "usp3",
          "usp4", "usp5", "dodani", "position_in_store_array", "category_ids", "updated_at"]
BASE_FILTER = [{"terms": {"visibility": [2, 3, 4]}}, {"terms": {"status": [0, 1]}}]

_last = 0.0


def fetch(url, body=None, headers=None):
    global _last
    wait = 1.0 - (time.monotonic() - _last)
    if wait > 0:
        time.sleep(wait)
    h = {"User-Agent": UA, "Accept-Language": "cs-CZ,cs;q=0.9", "Accept": "application/json, */*"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"bauhaus: HTTP {e.code} for {url}: {e.read()[:200]!r}")
    finally:
        _last = time.monotonic()
    if raw[:2] == b"\x1f\x8b":  # integration.prefixbox.com serves gzip whatever was asked
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def fetch_json(url, body=None, headers=None):
    text = fetch(url, body, headers)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        sys.exit(f"bauhaus: not JSON from {url}: {text[:200]!r}")


def num(x):
    if x is None:
        return None
    x = round(float(x), 2)
    return int(x) if x == int(x) else x


# ---------- catalog (Vue Storefront Elasticsearch proxy) ----------

def catalog(index, body):
    """POST with paging and sort in the body: the query-string form the site uses has '&'."""
    return fetch_json(f"{CATALOG}/{index}/_search", body)


def attribute_options(codes):
    """attribute_code -> {"label": frontend label, "options": {id: label}}."""
    if not codes:
        return {}
    d = catalog("attribute", {"size": len(codes), "_source": ["attribute_code", "frontend_label", "options"],
                              "query": {"bool": {"filter": {"terms": {"attribute_code": sorted(codes)}}}}})
    out = {}
    for h in d["hits"]["hits"]:
        s = h["_source"]
        out[s["attribute_code"]] = {"label": s.get("frontend_label"),
                                    "options": {str(o["value"]): o["label"] for o in s.get("options") or []}}
    return out


def category_of(url):
    """Category URL (/<slug>-<pimcore id>) -> category doc; also accepts a numeric category id."""
    if re.fullmatch(r"\d+", url):
        flt = {"terms": {"id": [int(url)]}}
    else:
        flt = {"terms": {"url_path": [urlsplit(url).path.strip("/")]}}
    d = catalog("category", {"size": 1, "query": {"bool": {"filter": flt}}})
    hits = d["hits"]["hits"]
    if not hits:
        sys.exit(f"bauhaus: no category for {url} - pass a category page URL such as {BASE}/svetelne-retezy-243963")
    return hits[0]["_source"]


def categories_by_name(names):
    """Leaf category names (from Prefixbox facets) -> list URLs; a name can match several categories."""
    if not names:
        return {}
    d = catalog("category", {"size": 50, "_source": ["name", "url_path", "id"],
                             "query": {"bool": {"filter": {"terms": {"name.keyword": sorted(names)}}}}})
    out = {}
    for h in d["hits"]["hits"]:
        s = h["_source"]
        out.setdefault(s["name"], []).append(f"{BASE}/{s['url_path']}")
    return out


def price_of(s):
    """The proxy fills *_incl_tax from price + tax_class_id; those must be in _source."""
    return num(s.get("final_price_incl_tax") or s.get("price_incl_tax"))


def was_of(s):
    """history_min_price is what the page strikes through next to "Ušetříte N%"."""
    h = s.get("history_min_price") or {}
    if h.get("percentage_discount") and h.get("min_price"):
        return num(h["min_price"]), h["percentage_discount"]
    return None, None


def unit_price_of(s, units):
    if not s.get("prepocetceny"):
        return None
    try:
        value = float(s.get("prepoctenacena") or 0)
    except ValueError:
        return None
    if not value:
        return None
    unit = units.get(str(s.get("jednotkaprepoctu")), s.get("jednotkaprepoctu"))
    return f"{num(value)} Kč / {s.get('prepoctenemnozstvi') or 1} {unit}"


def stores_of(rows):
    """sku -> {code: qty} from the bulk stock endpoint (one POST per page)."""
    out = {}
    for r in rows:
        out.setdefault(r["product_sku"], {})[r["code"]] = num(r["qty"]) if r.get("status") == "1" else 0
    return out


def stock_many(skus):
    if not skus:
        return {}
    return stores_of(fetch_json(STOCK_MANY, {"store": "", "skus": skus}).get("result") or [])


def ratings(skus):
    """sku -> (average, count) over all reviews ("collection_source": "all")."""
    out = {}
    for i in range(0, len(skus), 50):  # the endpoint answers "too many values, maximum is 50"
        result = fetch_json(RATINGS + ",".join(skus[i:i + 50])).get("result")
        if not isinstance(result, list):
            sys.exit(f"bauhaus: ratings endpoint error: {json.dumps(result, ensure_ascii=False)[:300]}")
        for r in result:
            for c in r.get("ratings") or []:
                if c.get("collection_source") == "all" and c.get("count"):
                    out[r["product_id"]] = (c["average_rating"], c["count"])
    return out


def pick_store(arg):
    if arg is None:
        return None
    def plain(s):
        return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if c.isalnum())

    key = plain(arg)
    for code, (slug, name) in STORES.items():
        if key and (key in {code, slug} or key in plain(name)):
            return code
    sys.exit(f"bauhaus: unknown store {arg!r}; one of: " + ", ".join(f"{s} ({c})" for c, (s, _) in STORES.items()))


def stock_summary(per_store, store):
    held = {c: q for c, q in per_store.items() if q > 0}
    out = {"stores_in_stock": len(held)}
    if store:
        out["store_qty"] = per_store.get(store, 0)
    return out


# ---------- list ----------

def list_rows(hits, store, want_ratings=True):
    sources = [h["_source"] for h in hits]
    skus = [s["sku"] for s in sources]
    stock = stock_many(skus)
    rates = ratings(skus) if want_ratings else {}
    attrs = attribute_options({"manufacturer", "jednotkaprepoctu"})
    brands = attrs.get("manufacturer", {}).get("options", {})
    units = attrs.get("jednotkaprepoctu", {}).get("options", {})
    rows = []
    for s in sources:
        was, pct = was_of(s)
        rate = rates.get(s["sku"])
        rows.append({
            "name": s.get("name"),
            "sku": s["sku"],
            "brand": brands.get(str(s.get("manufacturer"))),
            "price": price_of(s),
            "was": was,
            "discount_pct": pct,
            "unit_price": unit_price_of(s, units),
            "spec": s.get("produktklammerung"),
            "online": "Dostupné online" if (s.get("stock") or {}).get("qty", 0) > 0 else "Nedostupné online",
            **stock_summary(stock.get(s["sku"], {}), store),
            "rating": rate[0] if rate else None,
            "reviews": rate[1] if rate else 0,
            "labels": [LABELS.get(x, x) for x in s.get("labels") or []] or None,
            "image": f"{BASE}/img/600/744/resize/catalog/product{s['image']}" if s.get("image") else None,
            "url": f"{BASE}/{s['url_path']}",
        })
    return rows


def list_cmd(a):
    cat = category_of(a.url)
    must = BASE_FILTER + [{"terms": {"stock.is_in_stock": [True]}}, {"terms": {"category_ids": [cat["id"]]}}]
    wanted = {}  # attribute code -> [option ids]
    for k, v in parse_qsl(urlsplit(a.url).query):  # filters already in a copied URL: ?manufacturer=7010
        if k not in {"sort", "page"}:
            wanted.setdefault(k, []).append(v)
    pairs = [("manufacturer", b) for b in a.brand] + [tuple(f.split("=", 1)) for f in a.filter if "=" in f]
    if any("=" not in f for f in a.filter):
        sys.exit("bauhaus: --filter wants CODE=VALUE (codes and values from `filters`)")
    if pairs:
        attrs = attribute_options({c for c, _ in pairs})
        for code, value in pairs:
            opts = attrs.get(code, {}).get("options", {})
            ids = [i for i, lab in opts.items() if lab.lower() == value.lower()] or ([value] if value.isdigit() else [])
            if not ids:
                sys.exit(f"bauhaus: no {code} value {value!r}; run `filters` for the exact labels")
            wanted.setdefault(code, []).extend(ids)
    for code, ids in wanted.items():
        must.append({"terms": {code: [int(i) if i.isdigit() else i for i in ids]}})
    rng = {}
    if a.min is not None:
        rng["gte"] = a.min / VAT - 0.5
    if a.max is not None:
        rng["lte"] = a.max / VAT + 0.5
    if rng:
        must.append({"range": {"final_price": rng}})
    body = {"track_total_hits": True, "_source": FIELDS, "query": {"bool": {"filter": {"bool": {"must": must}}}}}
    if a.sort:
        body["sort"] = SORTS[a.sort][1]
    store = pick_store(a.store)
    page, n = a.page, 0
    while True:
        body.update({"from": (page - 1) * LIST_PAGE, "size": LIST_PAGE})
        d = catalog("product", body)
        total = d["hits"]["total"]["value"]
        hits = d["hits"]["hits"]
        if n == 0:
            print(json.dumps({"category": cat["name"], "category_id": cat["id"], "page_url": f"{BASE}/{cat['url_path']}",
                              "filters": {k: v for k, v in wanted.items()}, "total": total,
                              "pages": -(-total // LIST_PAGE), "first_page": page,
                              "store": STORES[store][1] if store else None}, ensure_ascii=False))
        for r in list_rows(hits, store):
            print(json.dumps(r, ensure_ascii=False))
        n += 1
        if len(hits) < LIST_PAGE or page * LIST_PAGE >= total or (a.pages != "all" and n >= int(a.pages)):
            return
        page += 1


def filters_cmd(a):
    cat = category_of(a.url)
    codes = [c for c, v in (cat.get("filterable_attributes") or {}).items() if not v.get("hide") and c != "price"]
    must = BASE_FILTER + [{"terms": {"stock.is_in_stock": [True]}}, {"terms": {"category_ids": [cat["id"]]}}]
    d = catalog("product", {"size": 0, "query": {"bool": {"filter": {"bool": {"must": must}}}},
                            "aggs": {c: {"terms": {"field": c, "size": 200}} for c in codes}})
    attrs = attribute_options(set(codes))
    print(json.dumps({"category": cat["name"], "category_id": cat["id"], "total": d["hits"]["total"]["value"]},
                     ensure_ascii=False))
    for c in codes:
        buckets = d.get("aggregations", {}).get(c, {}).get("buckets", [])
        if not buckets:
            continue
        opts = attrs.get(c, {}).get("options", {})
        values = [{"value": opts.get(str(b["key"]), str(b["key"])), "id": b["key"], "count": b["doc_count"]}
                  for b in buckets if str(b["key"]) != "0"]
        unset = sum(b["doc_count"] for b in buckets if str(b["key"]) == "0")
        print(json.dumps({"code": c, "title": attrs.get(c, {}).get("label"), "values": values,
                          "unset": unset or None}, ensure_ascii=False))


# ---------- search (Prefixbox) ----------

def prefixbox_config():
    """apiKeys["prefixbox-ai-search-key"] and the search box tracker from the integration script."""
    js = fetch(f"https://integration.prefixbox.com/{PREFIXBOX_SITE}")
    key = re.search(r'"prefixbox-ai-search-key"\s*:\s*"([0-9a-f]+)"', js)
    box = re.search(r'"SearchEngineConfiguration"\s*:\s*\{[^{}]*?"BoxTracker"\s*:\s*"([0-9a-f-]+)"', js)
    if not key or not box:
        sys.exit("bauhaus: Prefixbox key or box tracker not found in the integration script - layout changed")
    return key.group(1), box.group(1)


def odata(field, values):
    return "(" + " or ".join(f"({field} eq '{v.replace(chr(39), chr(39) * 2)}')" for v in values) + ")"


def search_cmd(a):
    key, box = prefixbox_config()
    parts = []
    if a.brand:
        parts.append(odata("brand", a.brand))
    if a.min is not None:
        parts.append(f"(price ge {a.min})")
    if a.max is not None:
        parts.append(f"(price le {a.max})")
    flt = "(" + " and ".join(parts) + ")" if parts else ""
    store = pick_store(a.store)
    page, n = a.page, 0
    while True:
        params = {"btr": box, "filter": flt, "orderby": SORTS[a.sort][0] if a.sort else "", "top": SEARCH_PAGE,
                  "page": page, "useMerchandising": "true", "pattern": " ".join(a.query)}
        d = fetch_json(f"{PREFIXBOX_SEARCH}?{urlencode(params, quote_via=quote)}",
                       headers={"ocp-apim-subscription-key": key, "Referer": f"{BASE}/"})
        docs = [x["document"] for x in d.get("documents") or []]
        total = d.get("count") or 0
        if n == 0:
            facets = {f["name"]: f.get("values") or [] for f in d.get("filters") or []}
            leaves = {v["name"].split("|")[-1]: v["count"] for v in facets.get("category", [])}
            urls = categories_by_name(set(leaves))
            print(json.dumps({
                "query": " ".join(a.query), "total": total, "pages": -(-total // SEARCH_PAGE), "first_page": page,
                "categories": [{"name": nm, "count": c, "urls": urls.get(nm, [])} for nm, c in leaves.items()],
                "brands": {v["name"]: v["count"] for v in facets.get("brand", [])},
                "store": STORES[store][1] if store else None}, ensure_ascii=False))
        skus = [x["sku"] for x in docs]
        stock = stock_many(skus) if store else {}
        rates = ratings(skus)
        for x in docs:
            was = x.get("minPrice")
            price = x.get("priceValue")
            rate = rates.get(x["sku"])
            row = {
                "name": x.get("displayText"), "sku": x["sku"], "brand": x.get("brand"),
                "price": num(price), "was": num(was) if was and price and was > price else None,
                "spec": x.get("alternativeDisplayText"),
                "online": x.get("displayAvailability"), "stores": x.get("availableStoreCount"),
                "rating": rate[0] if rate else None, "reviews": rate[1] if rate else 0,
                "category": x.get("category"), "image": x.get("imageUrl"), "url": x.get("url"),
            }
            if store:
                row["store_qty"] = stock.get(x["sku"], {}).get(store, 0)
            print(json.dumps(row, ensure_ascii=False))
        n += 1
        if len(docs) < SEARCH_PAGE or page * SEARCH_PAGE >= total or (a.pages != "all" and n >= int(a.pages)):
            if not docs and n == 1:
                sys.exit("bauhaus: no results")
            return
        page += 1


# ---------- product ----------

def product_cmd(a):
    arg = a.product.strip()
    m = re.search(r"-(\d{6,})/?(?:[?#].*)?$", arg) or re.fullmatch(r"(\d{6,})", arg)
    if not m:
        sys.exit("bauhaus: pass a product URL (…-<artikl number>) or the artikl number")
    sku = m.group(1)
    d = catalog("product", {"size": 1, "_source": FIELDS,
                            "query": {"bool": {"filter": {"terms": {"sku": [sku]}}}}})
    if not d["hits"]["hits"]:
        sys.exit(f"bauhaus: no product with artikl number {sku}")
    s = d["hits"]["hits"][0]["_source"]
    per_store = stores_of(fetch_json(STOCK_ONE + sku).get("result") or []).get(sku, {})
    rate = ratings([sku]).get(sku)
    attrs = attribute_options({"manufacturer", "jednotkaprepoctu", "zaruka", "ospres"})
    opt = lambda code, v: attrs.get(code, {}).get("options", {}).get(str(v))
    was, pct = was_of(s)
    store = pick_store(a.store)
    shelves = s.get("position_in_store_array") or {}

    def shelf(code):
        locs = shelves.get(code) or []
        main = [x for x in locs if x.get("main_warehouse_location") == "Yes"] or locs
        return [{"department": (x.get("department") or "").strip() or None, "regal": x.get("shelf"), "misto": x.get("field")}
                for x in main] or None

    tiers = [{"from_qty": t["qty"], "price": num(t["value"])} for t in s.get("tier_prices") or []]
    out = {
        "name": s.get("name"),
        "sku": sku,
        "ean": s.get("ean"),
        "brand": opt("manufacturer", s.get("manufacturer")),
        "spec": s.get("produktklammerung"),
        "price": price_of(s),
        "was": was,
        "discount_pct": pct,
        "unit_price": unit_price_of(s, attrs.get("jednotkaprepoctu", {}).get("options", {})),
        "tier_prices": tiers or None,
        "online": "Dostupné online" if (s.get("stock") or {}).get("qty", 0) > 0 else "Nedostupné online",
        "online_qty": (s.get("stock") or {}).get("qty"),
        "pickup": opt("ospres", s.get("ospres")),
        "stores": [{"store": STORES.get(c, (c, c))[1], "code": c, "qty": q, "shelf": shelf(c) if q else None}
                   for c, q in sorted(per_store.items(), key=lambda kv: -kv[1])],
        "stores_in_stock": sum(1 for q in per_store.values() if q > 0),
        "warranty": opt("zaruka", s.get("zaruka")),
        "labels": [LABELS.get(x, x) for x in s.get("labels") or []] or None,
        "rating": rate[0] if rate else None,
        "reviews": rate[1] if rate else 0,
        "usp": [s[k] for k in ("usp1", "usp2", "usp3", "usp4", "usp5") if s.get(k)] or None,
        "in_box": s.get("dodani"),
        "category": s.get("category_tree"),
        "image": f"{BASE}/img/600/744/resize/catalog/product{s['image']}" if s.get("image") else None,
        "url": f"{BASE}/{s['url_path']}",
    }
    if store:
        out["store"] = {"name": STORES[store][1], "qty": per_store.get(store, 0), "shelf": shelf(store)}
    print(json.dumps(out, ensure_ascii=False))


# ---------- stores ----------

def stores_cmd(_):
    html = fetch(f"{BASE}/odborna-centra/")
    i = html.find("window.__INITIAL_STATE__=")
    if i < 0:
        sys.exit("bauhaus: no __INITIAL_STATE__ on /odborna-centra/ - layout changed")
    state, _ = json.JSONDecoder().raw_decode(html[i + len("window.__INITIAL_STATE__="):])
    live = state.get("stores", {}).get("stores") or []
    for s in sorted(live, key=lambda s: s.get("name") or ""):
        code = s.get("warehouse_identifier")
        print(json.dumps({
            "name": s.get("name"), "code": code, "slug": s.get("store_identifier"),
            "address": f"{s.get('address')}, {s.get('postcode')} {s.get('city')}", "phone": s.get("phone"),
            "hours": {h["weekday"][:3]: f"{h['opens_at']}-{h['closes_at']}" for h in s.get("opening_hours") or []},
            "special_hours": [f"{h.get('label')}: {h.get('opens_at')}-{h.get('closes_at')}" for h in s.get("special_hours") or []] or None,
            "lat": float(s["latitude"]), "lon": float(s["longitude"]),
            "url": f"{BASE}/odborna-centra/{s.get('link')}",
            "in_script_table": code in STORES,
        }, ensure_ascii=False))
    gone = set(STORES) - {s.get("warehouse_identifier") for s in live}
    if gone:
        print(json.dumps({"warning": f"codes in the script's STORES table but not on the site: {sorted(gone)}"}))


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # piping into head must not traceback
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("search", "list"):
        p = sub.add_parser(name)
        if name == "search":
            p.add_argument("query", nargs="+")
        else:
            p.add_argument("url", help="category page URL, or a numeric category id")
            p.add_argument("--filter", action="append", default=[], metavar="CODE=VALUE",
                           help="facet value from `filters`, repeatable")
        p.add_argument("--brand", action="append", default=[], help="brand as printed, repeatable (OR)")
        p.add_argument("--min", type=int, help="price from, Kč")
        p.add_argument("--max", type=int, help="price to, Kč")
        p.add_argument("--sort", choices=sorted(SORTS))
        p.add_argument("--store", help="add this store's quantity to each row")
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--pages", default="1", help="how many pages to read, or 'all'")
    f = sub.add_parser("filters")
    f.add_argument("url")
    p = sub.add_parser("product")
    p.add_argument("product", help="product URL or artikl number")
    p.add_argument("--store", help="also print this store's quantity and shelf")
    sub.add_parser("stores")
    a = ap.parse_args()
    {"search": search_cmd, "list": list_cmd, "filters": filters_cmd, "product": product_cmd,
     "stores": stores_cmd}[a.cmd](a)


if __name__ == "__main__":
    main()
