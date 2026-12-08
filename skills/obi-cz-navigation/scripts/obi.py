"""Headless obi.cz reader. Prints JSON lines: a summary line, then one line per row.

  obi.py search QUERY [listing options]
  obi.py list CATEGORY_URL|ID [listing options]
  obi.py filters (CATEGORY_URL|ID | --q QUERY) [--store NNN]
  obi.py product URL|CODE [--store NNN] [--near LAT,LON] [--stores N]
  obi.py stock CODE... [--store NNN ...]
  obi.py stores [--near LAT,LON]

Listing options: --page N  --pages N|all  --sort cheapest|priciest|rating  --brand NAME
  --min KC  --max KC  --filter KEY=VALUE (key as `filters` prints it)  --color KEY  --rating N
  --online (orderable online only)  --store NNN (pick a store)  --in-store (in stock there only)

Run: uv run --with beautifulsoup4 python -I obi.py ...  (only `product` parses HTML)
Everything here is plain HTTP against the JSON the site's own frontend calls:
/find/suchen/... for listings, /article-service/store-availabilities/ for stock per
store, /api/disc/store/locator/ for the store list. A store is chosen the way the site
does it, with the obi_storeid cookie.
"""
import argparse
import json
import math
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode, urlsplit, parse_qsl

BASE = "https://www.obi.cz"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36"
ONLINE_STORE = "000"  # store-availabilities lists the e-shop warehouse as store 000
SORTS = {"cheapest": {"preisSortierung": "asc"}, "priciest": {"preisSortierung": "desc"},
         "rating": {"bewertungSortierung": "desc"}}
_last_request = 0.0


def fetch(path, store=None, accept_404=False):
    """GET BASE+path, at least 1 s after the previous request. Returns (final URL, body)."""
    global _last_request
    wait = _last_request + 1.0 - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": UA, "Accept-Language": "cs-CZ,cs;q=0.9"}
    if store:
        headers["Cookie"] = f"obi_storeid={store}"
    url = path if path.startswith("http") else BASE + path
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            body, final = r.read().decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        # The search API answers a query with no hits as 404 with the usual JSON body.
        if accept_404 and e.code == 404:
            body, final = e.read().decode("utf-8", "replace"), url
        else:
            sys.exit(f"obi: HTTP {e.code} for {url}")
    finally:
        _last_request = time.monotonic()
    return final, body


def fetch_json(path, store=None):
    _, body = fetch(path, store, accept_404=True)
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        sys.exit(f"obi: not JSON from {path}: {body[:120]!r}")


def amount(p):
    """A price block of the API: vorKommaStellen "1 099" (NBSP), nachKommaStellen "-" or "94"."""
    if not p:
        return None
    whole = re.sub(r"\D", "", p.get("vorKommaStellen", ""))
    frac = p.get("nachKommaStellen", "")
    if not whole:
        return None
    return float(f"{whole}.{frac}") if frac.isdigit() else int(whole)


def real_unit(p):
    unit = (p or {}).get("einheit")
    return None if not unit or unit.startswith("{") else unit  # "{verkaufseinheit}" = per pack


def row(x):
    pr = x.get("preise") or {}
    primary, secondary = pr.get("preisPrimary"), pr.get("preisSecondary")
    # jsonLdPreis is what one sale unit (a piece, a pack of tiles) costs. For goods sold
    # by area the primary price is per m² and the pack price is the secondary one.
    price = float(x["jsonLdPreis"]) if x.get("jsonLdPreis") else amount(primary)
    unit_block = primary if real_unit(primary) else secondary if real_unit(secondary) else None
    was_block = pr.get("vergleichsPreisPrimary")
    was = amount(was_block)
    if was is not None and real_unit(was_block):  # strike price is per m² too: scale to the pack
        was = amount(pr.get("vergleichsPreisSecondary")) or was
    store = x.get("markt") or {}
    img = (x.get("bilder") or [{}])[0].get("urlSchema")
    return {
        "name": x.get("artikelName"),
        "code": x.get("artikelNummer"),
        "brand": x.get("markenName"),
        "category": x.get("kategorieName"),
        "price": price,
        "unit_price": amount(unit_block),
        "unit": real_unit(unit_block),
        "was": was,
        "discount": ((pr.get("ersparnis") or {}).get("formattedValue") or "").replace("\xa0", " ") or None,
        "promo_period": pr.get("promotionReleasePeriod"),
        "online": x.get("anzeigeOnlineBestellbarkeit"),
        "store": store.get("anzeigeText") if store.get("marktNummer") not in (None, ONLINE_STORE) else None,
        "store_avail": x.get("anzeigeMarktVerfuegbarkeit") if store.get("marktNummer") not in (None, ONLINE_STORE) else None,
        "rating": round(x["durchschnittBewertungen"], 2) if x.get("durchschnittBewertungen") else None,
        "reviews": x.get("anzahlBewertungen"),
        "sponsored": x.get("isSponsoredProductAd") or None,
        "image": img.replace("[PROFIL]", "pr07H") if img else None,
        "url": BASE + x["detailseitenUrl"] if x.get("detailseitenUrl") else None,
    }


def flatten_categories(nodes, level=1):
    for n in nodes or []:
        yield {"id": n.get("id"), "name": n.get("name"), "count": n.get("anzahl"), "level": level,
               "url": f"{BASE}/c/{n.get('id')}"}
        yield from flatten_categories(n.get("unterKategorien"), level + 1)


def facet(d, kind):
    return [f for f in ((d.get("filter") or {}).get("sortierbareFilter") or []) if f.get("filterAuspraegung") == kind]


PAGE_TO_API = {"page": "pageNumber", "minprice": "minpreis", "maxprice": "maxpreis", "basecolor": "grundfarben",
               "_brand": "marken", "_availability": "_availability", "rating": "rating", "categoryId": "kategorieId"}


def api_params_from_page_url(url):
    """Carry the filters of a URL copied from the browser over to the API's names."""
    params = {}
    for k, v in parse_qsl(urlsplit(url).query):
        if k in PAGE_TO_API:
            params[PAGE_TO_API[k]] = v
        elif k == "sortprice":
            params["preisSortierung"] = v
        elif k == "sortrating":
            params["bewertungSortierung"] = v
        elif k.startswith(("_textFilter", "_numberFilter")):
            params[k] = v
    return params


def listing_params(a):
    p = {}
    if a.sort:
        p.update(SORTS[a.sort])
    if a.brand:
        p["marken"] = ",".join(a.brand)
    if a.min is not None:
        p["minpreis"] = str(a.min)
    if a.max is not None:
        p["maxpreis"] = str(a.max)
    if a.color:
        p["grundfarben"] = ",".join(a.color)
    if a.rating:
        p["rating"] = str(a.rating)
    avail = (["online"] if a.online else []) + (["store"] if a.in_store else [])
    if avail:
        p["_availability"] = ",".join(avail)
    for item in a.filter:
        key, sep, value = item.partition("=")
        if not sep or not key.startswith(("_textFilter", "_numberFilter")):
            sys.exit(f"obi: --filter wants KEY=VALUE with the key from `filters`, got {item!r}")
        # Several values of one text facet are ORed, joined with ~~~ as the site does.
        p[key] = f"{p[key]}~~~{value}" if key in p else value
    return p


def read_pages(endpoint, params, store, page, pages, summary_extra):
    """Print the summary of the first page read, then return the rows of `pages` pages from `page` on."""
    collected, seen, n = [], set(), 0
    while True:
        q = dict(params, pageNumber=str(page)) if page > 1 else dict(params)
        url = endpoint + ("&" if "?" in endpoint else "?") + urlencode(q, quote_via=quote) if q else endpoint
        d = fetch_json(url, store)
        if n == 0:
            redirect = (d.get("redirect") or {}).get("redirectUrl")
            head = {"api_url": BASE + url, "total": d.get("gesamtanzahlErgebnisse"), "pages": d.get("seitenAnzahl"),
                    "first_page": page}
            if redirect:
                head["redirect"] = BASE + redirect if redirect.startswith("/") else redirect
            if store:
                head["store"] = store
            head.update(summary_extra(d))
            print(json.dumps(head, ensure_ascii=False))
            if redirect:
                return []
        found = d.get("ergebnisListe") or []
        for x in found:  # the first page can carry extra rows; never count one twice
            if x.get("artikelNummer") not in seen:
                seen.add(x.get("artikelNummer"))
                collected.append(row(x))
        n += 1
        last = d.get("seitenAnzahl") or 1
        if not found or page >= last or (pages != "all" and n >= pages):
            return collected
        page += 1


def category_id(arg):
    m = re.search(r"/c/(\d+)", arg) or re.fullmatch(r"\s*(\d+)\s*", arg)
    if not m:
        sys.exit(f"obi: not a category URL (…/c/<id>) or id: {arg!r}")
    return m.group(1)


def cmd_listing(a):
    pages = "all" if a.pages == "all" else int(a.pages)
    params = listing_params(a)
    if a.cmd == "search":
        query = " ".join(a.arg)
        endpoint = f"/find/suchen/suche/artikel?query={quote(query)}"
        extra = lambda d: {"query": query,
                           "categories": [c for c in flatten_categories(
                               (facet(d, "kategorieFilter") or [{}])[0].get("kategorien")) if c["level"] >= 2][:25]}
    else:
        raw = " ".join(a.arg)
        params = {**api_params_from_page_url(raw), **params}
        endpoint = f"/find/suchen/kategorie/{category_id(raw)}"
        # On a category the tree facet is the whole shop; aktiveKategorie is this category's own subtree.
        extra = lambda d: {"category": (d.get("seitenUeberschrift") or {}).get("titel") or d.get("kategorieName"),
                           "subcategories": [
                               {"id": c.get("id"), "name": c.get("name"), "url": BASE + c["urlPfad"] if c.get("urlPfad") else None}
                               for c in ((facet(d, "kategorieFilter") or [{}])[0].get("aktiveKategorie") or {}).get("unterKategorien") or []]}
    rows = read_pages(endpoint, params, a.store, a.page, pages, extra)
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))


def cmd_filters(a):
    if a.q:
        d = fetch_json(f"/find/suchen/suche/artikel?query={quote(a.q)}", a.store)
    else:
        d = fetch_json(f"/find/suchen/kategorie/{category_id(a.category)}", a.store)
    print(json.dumps({"total": d.get("gesamtanzahlErgebnisse")}, ensure_ascii=False))
    for f in (d.get("filter") or {}).get("sortierbareFilter") or []:
        kind = f.get("filterAuspraegung")
        if kind == "finelineFilter" and f.get("filterTyp") == "text":
            print(json.dumps({"option": "--filter", "key": f"_textFilter{f['filterId']}--{f['filterName']}",
                              "title": f["filterName"],
                              "values": [{"value": v["name"], "count": v.get("anzahl")} for v in f.get("filterWerte", [])]},
                             ensure_ascii=False))
        elif kind == "finelineFilter" and f.get("filterTyp") == "numerisch":
            unit = f.get("filterMasseinheit") or ""
            print(json.dumps({"option": "--filter", "key": f"_numberFilter{f['filterId']}--{f['filterName']}~{unit}",
                              "title": f["filterName"], "unit": unit, "min": f.get("filterMin"), "max": f.get("filterMax"),
                              "value_form": "MIN~MAX (either side may be empty)"}, ensure_ascii=False))
        elif kind == "markenFilter":
            print(json.dumps({"option": "--brand", "title": "Značka",
                              "values": [{"value": m["name"], "count": m.get("anzahl")} for m in f.get("marken", [])]},
                             ensure_ascii=False))
        elif kind == "farbFilter":
            print(json.dumps({"option": "--color", "title": "Barva",
                              "values": [{"value": c["key"], "name": c.get("name"), "count": c.get("anzahl")}
                                         for c in f.get("grundfarben", [])]}, ensure_ascii=False))
        elif kind == "preisFilter":
            print(json.dumps({"option": "--min/--max", "title": "Cena", "min": f.get("minPreis"), "max": f.get("maxPreis")}))
        elif kind == "verfuegbarkeitenFilter":
            store = f.get("imMarktVorraetig") or {}
            print(json.dumps({"option": "--online / --in-store", "title": "Dostupnost",
                              "online": (f.get("onlineBestellbar") or {}).get("anzahl"),
                              "in_store": store.get("anzahl"), "store_name": store.get("marktName")}, ensure_ascii=False))
        elif kind == "kundenBewertungenFilter":
            print(json.dumps({"option": "--rating", "title": "Hodnocení",
                              "values": [{"value": {"FUENF_STERNE": 5, "VIER_STERNE_ODER_MEHR": 4,
                                                    "DREI_STERNE_ODER_MEHR": 3}.get(r["range"], r["range"]),
                                          "count": r.get("anzahl")} for r in f.get("durchschnittBewertung", [])]}))


# ---------------------------------------------------------------- stores and stock

_stores = None


def stores():
    global _stores
    if _stores is None:
        d = fetch_json("/api/disc/store/locator/country/cz")
        _stores = {s["storeNumber"]: s for s in d.get("stores", []) if s.get("isActive") and s.get("lat")}
    return _stores


def km(a, b):
    (la1, lo1), (la2, lo2) = [(math.radians(x), math.radians(y)) for x, y in (a, b)]
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return round(2 * 6371 * math.asin(math.sqrt(h)), 1)


def parse_near(s):
    try:
        lat, lon = (float(v) for v in s.split(","))
        return lat, lon
    except ValueError:
        sys.exit(f"obi: --near wants LAT,LON, got {s!r}")


def store_stock(code):
    """{store number: pieces}. Stores without stock are left out by the site; 000 is the e-shop."""
    d = fetch_json(f"/article-service/store-availabilities/cz/{code}")
    if not isinstance(d, list):
        sys.exit(f"obi: unexpected store-availabilities answer for {code}: {str(d)[:120]}")
    return {x["storenumber"]: x.get("stock") for x in d}


def store_rows(stock, near, wanted=None):
    out = []
    for num, s in stores().items():
        if wanted and num not in wanted:
            continue
        if not wanted and not stock.get(num):
            continue
        r = {"store": num, "name": s["name"], "city": s.get("city"), "stock": stock.get(num, 0)}
        if near:
            r["km"] = km(near, (s["lat"], s["lon"]))
        out.append(r)
    out.sort(key=lambda r: r["km"] if near else -r["stock"])
    return out


def cmd_stores(a):
    near = parse_near(a.near) if a.near else None
    rows = []
    for num, s in stores().items():
        r = {"store": num, "name": s["name"], "street": s.get("street"), "zip": s.get("zip"), "city": s.get("city"),
             "hours": (s.get("hours") or "").replace("\n", "; ") or None, "phone": s.get("phone"),
             "reserve_and_collect": s.get("hasReserveAndCollect"), "url": s.get("url")}
        if near:
            r["km"] = km(near, (s["lat"], s["lon"]))
        rows.append(r)
    rows.sort(key=lambda r: r["km"] if near else r["store"])
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))


def cmd_stock(a):
    wanted = set(a.store) if a.store else None
    for code in a.codes:
        code = re.sub(r".*/p/(\d+).*", r"\1", code)
        stock = store_stock(code)
        print(json.dumps({"code": code, "online_stock": stock.get(ONLINE_STORE, 0),
                          "stores": store_rows(stock, None, wanted)}, ensure_ascii=False))


# ---------------------------------------------------------------- product page

def cmd_product(a):
    from bs4 import BeautifulSoup  # only this subcommand parses HTML

    arg = a.target.strip()
    path = arg if arg.startswith("http") else f"/p/{arg}"
    final, html = fetch(path, a.store)
    s = BeautifulSoup(html, "html.parser")
    def clean(el):
        if not el:
            return None
        return re.sub(r"\(\s+|\s+\)", lambda m: m.group().strip(), " ".join(el.get_text(" ", strip=True).split()))

    code_in = s.select_one('input[name="code"]')
    if not code_in:
        sys.exit(f"obi: no product on {final} (no input[name=code]) - wrong URL, or the layout changed")
    code = code_in.get("value")

    # Two copies of the price block exist; the one shown is the one without display:none.
    blocks = [b for b in s.select(".buybox .strike-price-omnibus-switch") if "display:none" not in (b.get("style") or "").replace(" ", "")]
    box = blocks[0] if blocks else s.select_one(".buybox")
    num = lambda t: (lambda m: float(m.group(1).replace(" ", "").replace("\xa0", "").replace(",", ".")) if m else None)(
        re.search(r"([\d \xa0]+(?:,\d+)?)", (t or "").replace(",-", "")))
    # Delivery (hd) and reserve-in-store (rua) prices; a product with neither channel
    # open has only the bare price span, without the two labels.
    hd_txt = clean(box.select_one(".price-switch-label__hd")) or clean(box.select_one(".font-xl"))
    rua_txt = clean(box.select_one(".price-switch-label__rua"))
    pack_txt = next((clean(d) for d in box.select("div.font-xs") if "Prodejní jednotka" in d.get_text()), None)
    unit = (re.search(r"/\s*(\S+)\s*$", hd_txt or "") or [None, None])[1]
    # Goods sold by area show the price and the struck price per m²; the cart charges per pack.
    price = num(pack_txt) if pack_txt else num(hd_txt)
    unit_price = num(hd_txt) if pack_txt else None
    was = num(clean(box.select_one("del")))
    was_unit_price = was if pack_txt else None
    if was is not None and pack_txt and unit_price:
        was = round(was * price / unit_price, 2)

    def channel(value):
        inp = s.select_one(f'.buybox input[name="channel"][value="{value}"]')
        lab = inp.find_parent("label") if inp else None
        return {"text": clean(lab.select_one(".radio-text")) if lab else None,
                "possible": bool(inp) and not inp.has_attr("disabled")}

    rating_el = s.select_one('.ratingbar span[class^="star-"]')
    rating = None
    if rating_el:
        m = re.match(r"star-(\d+)(?:-(\d+))?", rating_el["class"][0])
        rating = float(f"{m.group(1)}.{m.group(2) or 0}") if m and m.group(1) != "0" else None
    reviews = next((int(m.group(1)) for el in s.select('a[href="#BVRRContainer"]')
                    if (m := re.search(r"\((\d+)\)", el.get_text()))), None)
    params = {}
    for t in s.select("table.c-datalist"):
        for tr in t.select("tbody tr"):
            th, td = tr.select_one("th"), tr.select_one("td")
            if th and td:
                params[clean(th).rstrip(":")] = clean(td)
    online_stock = s.select_one('input[name="ecmAvailability"]')
    img = s.select_one(".ads-previewslider__item a[href]")
    detail = {
        "name": clean(s.select_one('[data-ui-name="ads.overview-description.product-name.h1"]') or s.select_one("h1")),
        "code": code,
        "price": price,
        "unit_price": unit_price,
        "unit": unit if pack_txt else None,
        "store_price": num(rua_txt) if rua_txt and rua_txt != hd_txt else None,
        "was": was,
        "was_unit_price": was_unit_price,
        "discount": clean(box.select_one(".saving")),
        "delivery": channel("hd"),
        "pickup": channel("rua"),
        "selected_store": stores().get(a.store, {}).get("name") if a.store else None,
        "store_line": clean(s.select_one(".overview__available .overview__wrapper")) if a.store else None,
        "online_stock": int(online_stock["value"]) if online_stock and online_stock.get("value", "").isdigit() else None,
        "rating": rating,
        "reviews": reviews,
        "highlights": [clean(li) for li in s.select("ul.overview__detail-list li")] or None,
        "params": params or None,
        "category": [clean(x) for x in s.select('a.normal[wt_name^="breadcrumb.level"]')] or None,
        "image": ("https:" + img["href"]) if img and img["href"].startswith("//") else (img["href"] if img else None),
        "url": final,
    }
    print(json.dumps(detail, ensure_ascii=False))
    near = parse_near(a.near) if a.near else None
    rows = store_rows(store_stock(code), near)
    for r in rows[: a.stores] if a.stores else rows:
        print(json.dumps(r, ensure_ascii=False))


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # piping into head must not traceback
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("search", "list"):
        p = sub.add_parser(name)
        p.add_argument("arg", nargs="+", metavar="QUERY" if name == "search" else "CATEGORY")
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--pages", default="1", help="how many pages to read, or 'all'")
        p.add_argument("--sort", choices=list(SORTS), help="the site's own sort, applied before paging")
        p.add_argument("--brand", action="append", default=[], help="brand name as `filters` prints it, repeatable")
        p.add_argument("--min", type=int, help="price from, Kč")
        p.add_argument("--max", type=int, help="price to, Kč")
        p.add_argument("--color", action="append", default=[], help="colour key from `filters` (white, black …)")
        p.add_argument("--rating", type=int, choices=[3, 4, 5], help="at least this many stars")
        p.add_argument("--filter", action="append", default=[], metavar="KEY=VALUE", help="facet from `filters`, repeatable")
        p.add_argument("--online", action="store_true", help="orderable online only")
        p.add_argument("--store", help="store number (046 = Praha - Roztyly); rows then carry store_avail")
        p.add_argument("--in-store", action="store_true", help="in stock at --store only")
    f = sub.add_parser("filters")
    f.add_argument("category", nargs="?")
    f.add_argument("--q", help="facets of a search instead of a category")
    f.add_argument("--store")
    p = sub.add_parser("product")
    p.add_argument("target", metavar="URL|CODE")
    p.add_argument("--store", help="store number: adds the pickup line and that store's stock wording")
    p.add_argument("--near", help="LAT,LON: sort the stock-per-store lines by distance, add km")
    p.add_argument("--stores", type=int, help="print only the first N store lines")
    s = sub.add_parser("stock")
    s.add_argument("codes", nargs="+", metavar="CODE")
    s.add_argument("--store", action="append", default=[], help="only these stores, zeros included; repeatable")
    st = sub.add_parser("stores")
    st.add_argument("--near", help="LAT,LON: sort by distance, add km")
    a = ap.parse_args()
    if a.cmd in ("search", "list"):
        if a.in_store and not a.store:
            sys.exit("obi: --in-store needs --store NNN")
        return cmd_listing(a)
    if a.cmd == "filters":
        if not a.q and not a.category:
            sys.exit("obi: filters wants a category URL/id or --q QUERY")
        return cmd_filters(a)
    {"product": cmd_product, "stock": cmd_stock, "stores": cmd_stores}[a.cmd](a)


if __name__ == "__main__":
    main()
