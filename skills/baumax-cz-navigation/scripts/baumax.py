"""Headless baumax.cz reader. Prints JSON lines: a summary line, then one line per row.

  baumax.py search QUERY [--page N] [--pages N|all] [--sort cheapest|priciest]
  baumax.py list URL [--q WORDS] [--filter VALUE ...] [--range ID=FROM-TO ...] [--label akce|letak|novinky|vyprodej ...]
                     [--min N] [--max N] [--order popular|cheapest|priciest|name|name-desc|fastest|slowest]
                     [--page N] [--pages N|all] [--sort cheapest|priciest]
  baumax.py filters URL     the facets of a category: filter values to pass to --filter, with counts
  baumax.py product URL [--stores prague|all|none|ID,ID]
                            detail: price, regular and prior price, availability, delivery time, parameters,
                            then one stock line per store (default: the three Prague stores)

Run: uv run --with beautifulsoup4 python -I baumax.py ...
Search, category and product pages answer plain HTTP. Stock per store comes from the
/ajax/ endpoint behind the page's "Zkontrolovat" link: `product` takes a CSRF token from
/ajax/…get_e_data (the page's own handshake, cookies kept) and asks it per store.
`--order` is the site's own sort (?s=); `--sort` orders the collected rows locally
(search ignores ?s=).
"""

import argparse
import http.cookiejar
import json
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

BASE = "https://www.baumax.cz"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36"
ORDER = {"popular": "pd", "cheapest": "cg", "priciest": "cd", "name": "ng", "name-desc": "nd", "fastest": "rg", "slowest": "rd"}
LABEL = {"novinky": "1", "akce": "2", "vyprodej": "6", "letak": "7"}
HEADERS = {"User-Agent": UA, "Accept-Language": "cs-CZ,cs;q=0.9"}
# one cookie jar for the run: the stock endpoint's CSRF token belongs to the session
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def fetch(url):
    url = quote(url, safe=":/?&=%,+#")
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with OPENER.open(req, timeout=30) as r:
            final = r.geturl()
            html = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        sys.exit(f"baumax: HTTP {e.code} for {url}")
    return final, BeautifulSoup(html, "html.parser")


def clean(s):
    return " ".join((s or "").split()) or None


def text(el, sel):
    found = el.select_one(sel)
    return clean(found.get_text(" ", strip=True)) if found else None


def num(raw):
    """'1 090,00 Kč / ks', '939.00', '657,30Kč' -> float; None when there is no number."""
    m = re.search(r"\d[\d\s]*(?:[.,]\d+)?", (raw or "").replace("\xa0", " "))
    if not m:
        return None
    return float(re.sub(r"\s", "", m.group()).replace(",", "."))


def unit_of(raw):
    """'699,00 Kč / ks' -> 'ks'; 'Kč / m 2' -> 'm2'."""
    m = re.search(r"/\s*(.+)$", raw or "")
    return re.sub(r"\s+", "", m.group(1)) if m else None


def rows(soup):
    out = []
    for c in soup.select("div.sklep-produkt"):
        a = c.select_one("a.jq-title")
        data = c.select_one("input.product-data")
        if not a or not data:
            continue
        price_raw = text(c, ".jq-price")
        badges = [clean(b.get_text(" ")) for b in c.select(".type_offert_product > div") if "hide" not in b.get("class", []) and not any(k.endswith("_static") for k in b.get("class", []))]
        img = c.select_one("img.jq-image")
        out.append(
            {
                "name": clean(a.get_text(" ")),
                "id": data.get("data-id"),
                "price": num(price_raw),
                "unit": (data.get("data-jednostka") or unit_of(price_raw) or "").lower() or None,
                # "Naše běžná cena mimo propagační období": the regular price, set only during a promotion
                "regular": num(data.get("data-stara-cena")),
                # "Predchozí cena": the 30-day low before the discount (Czech law)
                "prior": num(data.get("data-historia-cen")),
                "badges": [b for b in badges if b] or None,
                "image": (img.get("data-original-src") or img.get("src")) if img else None,
                "url": a["href"],
            }
        )
    return out


def last_page(soup):
    """Highest page number linked from the pager: /page,N,…filtry.html (category) or /vyhledvn/N,[<cat>],strona.html (search)."""
    nums = [int(m) for a in soup.select("a[href]") for m in re.findall(r"(?:/page,(\d+),|/vyhledvn/(\d+),[^,/]*,strona\.html)", a["href"]) for m in m if m]
    return max(nums, default=1)


def page_url(url, page):
    if page <= 1:
        return url
    parts = urlsplit(url)
    path = parts.path
    if path.startswith("/vyhledvn/"):
        # /vyhledvn/szukaj.html -> /vyhledvn/N,,strona.html; /vyhledvn/<id>-<slug>,szukaj.html -> /vyhledvn/N,<id>-<slug>,strona.html
        m = re.match(r"^/vyhledvn/(?:\d+,)?([^,/]*),?(?:szukaj|strona)\.html$", path)
        if not m:
            sys.exit(f"baumax: unknown search URL {url}")
        path = f"/vyhledvn/{page},{m.group(1)},strona.html"
    else:
        path = re.sub(r"/page,\d+,", "/", path)
        m = re.match(r"^(/[^/]+/)(.*)$", path)
        rest = m.group(2) or "filtry.html"
        path = f"{m.group(1)}page,{page},{rest}"
    return urlunsplit(parts._replace(path=path))


def search_extra(soup, final):
    found = re.search(r"Bylo nalezeno\s+(\d+)", soup.get_text(" "))
    cats = []
    for a in soup.select(".type-filter_wyszukiwarka a[href]"):
        m = re.match(r"(.*?)\s*\((\d+)\)$", clean(a.get_text(" ")) or "")
        if m:
            cats.append({"name": m.group(1), "count": int(m.group(2)), "url": urljoin(final, a["href"])})
    hint = soup.select_one('a[href*="szukaj="][title]') if "Měli jste na mysli" in soup.get_text() else None
    return {"total": int(found.group(1)) if found else 0, "did_you_mean": clean(hint.get_text()) if hint else None, "categories": cats}


def read_pages(url, page, pages, extra=None):
    collected, n = [], 0
    while True:
        final, soup = fetch(page_url(url, page))
        found = rows(soup)
        if n == 0:
            last = last_page(soup)
            head = {"page_url": final, "pages": last, "first_page": page}
            head.update(extra(soup, final) if extra else {})
            print(json.dumps(head, ensure_ascii=False))
        collected += found
        n += 1
        if not found or page >= last or (pages != "all" and n >= pages):
            break
        page += 1
        time.sleep(1)
    return collected


def emit(collected, sort):
    if sort:
        priced = sorted((r for r in collected if r["price"] is not None), key=lambda r: r["price"], reverse=sort == "priciest")
        collected = priced + [r for r in collected if r["price"] is None]
    for r in collected:
        print(json.dumps(r, ensure_ascii=False))


def build_list_url(url, a):
    """Category filter URL, as the site's own form builds it:
    /<category>/[page,N,]<sorted opcje values>,filtry.html?<sorted c=, q=, s=, t=>"""
    parts = urlsplit(url)
    m = re.match(r"^(/[^/]+/)(?:page,\d+,)?(.*?)(?:,?filtry\.html)?$", parts.path)
    if not m:
        sys.exit(f"baumax: not a category URL: {url}")
    base, existing = m.group(1), m.group(2)
    opcje = [v for v in re.findall(r"(?:[a-z]+,\d+,[^,]+,[^,]+|pcr,[^,]+)", existing)]
    opcje += a.filter
    for r in a.range:
        rid, _, span = r.partition("=")
        lo, _, hi = span.partition("-")
        opcje.append(f"i,{rid},{lo},{hi}")
    query = dict(parse_qsl(parts.query))
    if a.min is not None or a.max is not None:
        query["c"] = f"{a.min if a.min is not None else ''},{a.max if a.max is not None else ''}"
    if a.q:
        query["q"] = a.q
    if a.order:
        query["s"] = ORDER[a.order]
    if a.label:
        query["t"] = ",".join(sorted(LABEL[x] for x in a.label))
    path = base + (",".join(sorted(set(opcje))) + ",filtry.html" if opcje else "")
    qs = "&".join(f"{k}={quote(v, safe=',')}" for k, v in sorted(query.items()))
    return urlunsplit(parts._replace(path=path, query=qs))


def filters(url):
    _, soup = fetch(url)
    form = soup.select_one("div.filters-open") or soup
    for blk in form.select(".type-filter"):
        title = text(blk, ".title")
        boxes = blk.select('input[type=checkbox][name^="opcje_"], input[type=checkbox][name^="label_"]')
        ranges = blk.select('input[name^="opcje_"][name$="[od]"]')
        if boxes:
            values = []
            for box in boxes:
                lab = blk.select_one(f'label[for="{box.get("id")}"]')
                m = re.match(r"(.*?)\s*\((\d+)\)$", clean(lab.get_text(" ")) if lab else "")
                label = m.group(1) if m else (clean(lab.get_text(" ")) if lab else None)
                values.append({"value": box.get("value"), "label": label, "count": int(m.group(2)) if m else None})
            kind = "label" if boxes[0]["name"].startswith("label_") else "filter"
            print(json.dumps({"title": title, "kind": kind, "values": values}, ensure_ascii=False))
        for r in ranges:
            rid = re.search(r"opcje_(\d+)", r["name"]).group(1)
            print(json.dumps({"title": title, "kind": "range", "id": rid}, ensure_ascii=False))


def product(url, which="prague"):
    final, soup = fetch(url)
    ld = {}
    for s in soup.select('script[type="application/ld+json"]'):
        try:
            d = json.loads(s.get_text())
        except json.JSONDecodeError:
            continue
        if d.get("@type") == "Product":
            ld = d
    if not ld and not soup.select_one(".karta-produktu"):
        sys.exit(f"baumax: no product on {final} - not a /vrobek/ page, or the layout changed")
    box = soup.select_one(".produkt-prawa") or soup
    dane = soup.select_one(".zakladka-opis .dane") or soup

    def field(label):
        for p in dane.select("p"):
            if (text(p, ".label") or "").startswith(label):
                return text(p, ".value")
        return None

    price_line = text(box, "p.cena")
    promo = text(box, ".promocja_od_do")
    stores = []
    for row in soup.select(".dostepnosc-w-sklepie-sklep"):
        link = row.select_one("a.sprawdz_dostepnosc")
        stores.append({"store": text(row, ".dostepnosc-w-sklepie-nazwa"), "address": text(row, ".dostepnosc-w-sklepie-adres"), "id_sklepu": link.get("data-id-sklepu") if link else None, "id_magazynu": link.get("data-id-magazynu") if link else None, "kod_produktu": link.get("data-kod-produktu") if link else None})
    offers = ld.get("offers") or {}
    out = {
        "name": clean(ld.get("name")) or text(soup, "h1.tytul"),
        "id": (re.search(r",(\d+)\.html", final) or [None, None])[1],
        "code": field("Kód") or ld.get("mpn"),
        "brand": field("Značka") or ld.get("brand"),
        "price": num(text(box, ".js-cena")) or num(offers.get("price")),
        "unit": unit_of(re.sub(r"Jednotková cena.*", "", price_line or "")),
        "package_price": num(text(box, ".js-cena-bazowa")),  # "Jednotková cena: 893,26 Kč / bal."
        "package_unit": unit_of(text(box, ".js-cena-bazowa")),
        "regular": num(text(box, ".cena_katalogowa .stara-cena")),
        "prior": num(text(box, ".jq-historical")),
        "promo": promo.replace("Akce platí ", "") if promo else None,
        "badges": [clean(b.get_text(" ")) for b in soup.select(".karta-produktu .type_offert_product > div") if "hide" not in b.get("class", []) and not any(k.endswith("_static") for k in b.get("class", []))] or None,
        "availability": field("Dostupnost"),
        "delivery": field("Předpokládaná lhůta dodání"),
        "ld_avail": (offers.get("availability") or "").rsplit("/", 1)[-1] or None,
        "params": {clean(c.select_one(".label").get_text()).rstrip(" :"): text(c, ".value") for c in soup.select(".zakladka-opis .cecha") if c.select_one(".label")} or None,
        "categories": [clean(a.get_text()) for a in soup.select(".breadcrumbs a")][1:] or None,  # every category it is in, not a path
        "image": ld.get("image"),
        "stores": len(stores) or None,  # stores that stock the line; none = e-shop only
        "url": final,
    }
    print(json.dumps(out, ensure_ascii=False))
    if which != "none" and stores:
        stock(soup, final, stores, which)


def ajax(path, referer, data, headers):
    req = urllib.request.Request(BASE + path, data=data, method="POST", headers={**HEADERS, "Referer": referer, **headers})
    with OPENER.open(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def stock(soup, final, stores, which):
    """One line per chosen store, from the endpoint behind the page's "Zkontrolovat" link.
    The page shows only k dispozici / nedostupný; the endpoint gives the count (`zapas`)."""
    script = soup.find(string=re.compile(r"ajaxLinks\.sprawdzDostepnosc"))
    links = dict(re.findall(r'ajaxLinks\.(\w+)\s*=\s*"([^"]+)"', str(script or "")))
    if not {"get_e_data", "sprawdzDostepnosc"} <= links.keys():
        sys.exit(f"baumax: no ajaxLinks for the stock check on {final} - the layout changed")
    if which == "prague":
        chosen = [s for s in stores if "Praha" in (s["store"] or "")]
    elif which == "all":
        chosen = stores
    else:
        ids = set(which.split(","))
        chosen = [s for s in stores if s["id_sklepu"] in ids]
    # the page's own handshake: POST the (empty) local cart, get the CSRF token back as `edata`
    token = ajax(links["get_e_data"], final, json.dumps({"ls_cart": None}).encode(), {"Content-Type": "application/json"}).get("edata")
    if not token:
        sys.exit("baumax: no CSRF token (edata) from get_e_data - the handshake changed")
    for s in chosen:
        body = urlencode({"id_sklepu": s["id_sklepu"], "id_magazynu": s["id_magazynu"], "kod_produktu": s["kod_produktu"]}).encode()
        j = ajax(links["sprawdzDostepnosc"], final, body, {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest", "X-CSRF-Token": token})
        qty = int(j["zapas"]) if str(j.get("zapas", "")).lstrip("-").isdigit() else None
        print(json.dumps({"store": (j.get("sklep") or {}).get("nazwa") or s["store"], "address": s["address"], "id_sklepu": s["id_sklepu"], "qty": qty, "available": None if qty is None else qty > 0, "error": j.get("error") or None}, ensure_ascii=False))
        time.sleep(0.7)


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # piping into head must not traceback
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("search", "list"):
        p = sub.add_parser(name)
        p.add_argument("arg", nargs="+", metavar="QUERY" if name == "search" else "URL")
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--pages", default="1", help="how many pages to read, or 'all'")
        p.add_argument("--sort", choices=["cheapest", "priciest"], help="order the collected rows locally")
        if name == "list":
            p.add_argument("--q", help="keyword inside the category (?q=)")
            p.add_argument("--filter", action="append", default=[], metavar="VALUE", help="facet value from `filters`, e.g. c,254,171,bosch; repeatable (OR within a facet)")
            p.add_argument("--range", action="append", default=[], metavar="ID=FROM-TO", help="numeric facet from `filters` (kind range)")
            p.add_argument("--label", action="append", default=[], choices=sorted(LABEL))
            p.add_argument("--min", type=int, help="price from, Kč")
            p.add_argument("--max", type=int, help="price to, Kč")
            p.add_argument("--order", choices=sorted(ORDER), help="the site's own sort (?s=)")
    sub.add_parser("filters").add_argument("url")
    p = sub.add_parser("product")
    p.add_argument("url")
    p.add_argument("--stores", default="prague", metavar="prague|all|none|ID,ID", help="stock lines: the three Prague stores (default), all 23, none, or id_sklepu values")
    a = ap.parse_args()
    if a.cmd == "filters":
        return filters(a.url)
    if a.cmd == "product":
        return product(a.url, a.stores)
    pages = "all" if a.pages == "all" else int(a.pages)
    if a.cmd == "search":
        url = f"{BASE}/vyhledvn/szukaj.html?" + urlencode({"szukaj": " ".join(a.arg)})
        found = read_pages(url, a.page, pages, search_extra)
    else:
        url = " ".join(a.arg)
        narrowed = a.q or a.filter or a.range or a.label or a.min is not None or a.max is not None or a.order
        if narrowed and "/vyhledvn/" in url:
            sys.exit("baumax: --q/--filter/--range/--label/--min/--max/--order work on category URLs, not on search URLs")
        if narrowed:
            url = build_list_url(url, a)
        found = read_pages(url, a.page, pages, search_extra if "/vyhledvn/" in url else None)
    if not found:
        sys.exit("baumax: no products (div.sklep-produkt) - nothing matched (see did_you_mean), or the layout changed")
    emit(found, a.sort)


if __name__ == "__main__":
    main()
