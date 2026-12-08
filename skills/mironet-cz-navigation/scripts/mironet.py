"""Headless mironet.cz reader. Prints JSON lines: a summary line, then one line per row.

  mironet.py search QUERY [--sort S] [--stock] [--page N] [--pages N|all]
  mironet.py list URL [--q WORDS] [--filter pnID=VALUE ...] [--min N] [--max N]
                      [--sort S] [--stock] [--page N] [--pages N|all]
  mironet.py filters URL          the facets of a category: pnID, title, values with counts
  mironet.py stores CODE          availability in each store for one order code
  mironet.py history URL [--days 30|180]   price history of one product (+dp<id>/ URL)

  --sort top|cheapest|priciest|name|newest|discount is the site's own sort (sort=<n>),
  so page 1 of `--sort cheapest` is the cheapest of the whole listing.
  --stock adds each row's stock lines (one extra request per page).

Run: uv run --with beautifulsoup4 python -I mironet.py ...
Listings, search, stock (sklad.mironet.cz) and price history answer plain HTTP. Product
pages do not: they redirect to an "Ověřte, že nejste robot" check, so product detail
(warranty, sale note) is read in a browser with mironet-browser.js.
"""
import argparse
import json
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

BASE = "https://www.mironet.cz"
PER_PAGE = 24
SORTS = {"top": "0", "cheapest": "1", "priciest": "2", "name": "3", "newest": "6", "discount": "5"}
STOCK = "https://sklad.mironet.cz/jtd_axstoreShort.php"
STORES = "https://sklad.mironet.cz/jtd_axstoreFillAll.php"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36"


def get(url, data=None, headers=None):
    """GET, or POST when `data` is given; returns (final URL, body text)."""
    hdrs = {"User-Agent": UA, "Accept-Language": "cs-CZ,cs;q=0.9", **(headers or {})}
    body = urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            final = r.geturl()
            text_ = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        sys.exit(f"mironet: HTTP {e.code} for {url}")
    if "/altcha/" in final:
        # A search for an exact order code redirects to the product page, which is behind the check too.
        sys.exit(f"mironet: bot check (altcha) on {url} - product pages are browser-only, use mironet-browser.js")
    return final, text_


def fetch(url):
    final, html = get(url)
    return final, BeautifulSoup(html, "html.parser")


def get_json(url, data=None, headers=None):
    _, body = get(url, data, headers)
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        sys.exit(f"mironet: not JSON from {url}: {body[:200]!r}")


def czk(raw):
    digits = re.sub(r"\D", "", (raw or "").split(",")[0])
    return int(digits) if digits else None


def text(el, sel):
    found = el.select_one(sel)
    return " ".join(found.get_text(" ", strip=True).split()) if found else None


def with_params(url, extra):
    """Merge query parameters into a URL; list values become repeated keys (pn4293[]=A&pn4293[]=B)."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in extra]
    for k, v in extra.items():
        query += [(k, x) for x in v] if isinstance(v, list) else [(k, v)]
    return urlunsplit(parts._replace(query=urlencode(query)))


def filterable(url):
    """Category URLs come as +c<id>/; filters and EXPT only apply on the +fc<id>/ form."""
    return re.sub(r"\+c(\d+)/", r"+fc\1/", url, count=1)


def total_of(soup):
    """#ItemCount reads "1312 produktů": the count after EXPT and filters."""
    return czk(text(soup, "#ItemCount"))


def rows(soup, final):
    out = []
    for it in soup.select("#productContainer div.item_b"):
        a = it.select_one("a.item_b_name")
        if not a:
            continue
        pid = it.get("id", "").rsplit("_", 1)[-1]
        badges = [b.get_text(strip=True) for b in it.select(".item-large-screen .ikonyAkceBox")]
        name = a.get_text(" ", strip=True)
        sk = it.select_one(".skladovost[rel]")
        out.append({
            "name": name,
            "code": it.get("data-code"),
            "id": pid,
            "price": czk(text(it, ".item_b_cena")),
            "was": czk(text(it, ".item_s_cena .trought")),
            "discount": text(it, ".item_s_cena .percent"),
            "condition": next((c for c in ("Rozbaleno", "Bazar", "Repasovaný") if name.startswith(c)), "Nové"),
            "badges": [b for b in badges if b] or None,
            "summary": text(it, ".item_b_popis"),
            "image": f"https://www.mironet.cz/Foto/s4/{it.get('data-code')}.webp" if it.get("data-code") else None,
            "url": urljoin(final, a["href"]),
            "_rel": sk["rel"] if sk else None,
        })
    return out


def add_stock(found):
    """Fill stock the way the page's JavaScript does: one POST of every card's rel to sklad.mironet.cz.

    The answer is JavaScript, `jQuery('.skladovost_<id>.skladovost_item').html("<html>")` per
    product, plus a `json` map {id: {soldout}}.
    """
    rels = [r["_rel"] for r in found if r["_rel"]]
    if not rels:
        return
    data = get_json(STOCK, {"x": "##".join(rels), "lg": "1"})
    lines = {}
    for pid, raw in re.findall(r"jQuery\('\.skladovost_(\d+)\.skladovost_\w+'\)\.html\(\"((?:[^\"\\]|\\.)*)\"\)",
                               data.get("html", "")):
        frag = BeautifulSoup(json.loads(f'"{raw}"'), "html.parser")
        lines[pid] = {"stock": text(frag, ".sklad1") or text(frag, ".sklad4"), "stock_qty": text(frag, ".sklad6")}
    sold = data.get("json") or {}
    for r in found:
        r.update(lines.get(r["id"], {"stock": None, "stock_qty": None}))
        r["sold_out"] = bool(sold.get(r["id"], {}).get("soldout")) if r["id"] in sold else None


def search_categories(soup, final):
    """Search pages list the categories the hits fall into: `incategories` links carry ?EXPT=<query>."""
    seen, cats = set(), []
    for sel, kind in (("#incategories a[href]", "with_query"), ("#categories a[href]", "category")):
        for a in soup.select(sel):
            url = urljoin(final, a["href"])
            if url not in seen:
                seen.add(url)
                cats.append({"name": " ".join(a.get_text(" ", strip=True).split()), "kind": kind, "url": url})
    return cats


def read_pages(url, page, pages, stock, summary_extra=None):
    """Print the summary of the first page read, then rows of `pages` pages from `page` on."""
    collected, n, last = [], 0, None
    while True:
        final, soup = fetch(with_params(url, {"PgID": str(page)}) if page > 1 else url)
        found = rows(soup, final)
        if stock:
            add_stock(found)
        if n == 0:
            total = total_of(soup)
            head = {"page_url": final, "total": total, "pages": -(-total // PER_PAGE) if total else None,
                    "first_page": page}
            head.update(summary_extra(soup, final) if summary_extra else {})
            print(json.dumps(head, ensure_ascii=False))
            last = head["pages"]
        collected += found
        n += 1
        if not found or len(found) < PER_PAGE or (last and page >= last) or (pages != "all" and n >= pages):
            break
        page += 1
        time.sleep(1)
    return collected


def emit(collected):
    for r in collected:
        r.pop("_rel", None)
        print(json.dumps(r, ensure_ascii=False))


def stores(code):
    """Availability per store: the store names come from the "Kdy zboží dostanu?" pop-up
    (/order/storedetail), the values from sklad.mironet.cz, keyed by `pobockasklad_<id>`."""
    _, soup = fetch(f"{BASE}/order/storedetail?{urlencode({'id': code, 'type': 'info'})}")
    names = {}
    for shop in soup.select("div.prodejna"):
        slot = shop.select_one("[class^=pobockasklad_]")
        if slot:
            names[slot["class"][0].removeprefix("pobockasklad_")] = text(shop, ".nazev_cena")
    if not names:
        sys.exit("mironet: no stores (div.prodejna) in /order/storedetail - layout changed")
    time.sleep(1)
    js = get_json(f"{STORES}?{urlencode({f'item[{code}]': 1})}").get("html", "")
    found = dict(re.findall(r"\.pobockasklad_(\w+)'\)\.html\('(.*?)'\);", js))
    if not found:
        sys.exit(f"mironet: no store availability for {code} - wrong order code?")
    for sid, name in names.items():
        raw = found.get(sid)
        avail = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True) if raw else None
        print(json.dumps({"store": name, "availability": avail,
                          "now": bool(raw and "dodani1" in raw)}, ensure_ascii=False))


def history(url, days):
    """Price history as the product page's "Transparentní historie ceny" button loads it.
    The endpoint answers 400 unless Referer is a product page and X-Requested-With is set."""
    m = re.search(r"\+dp(\d+)", url)
    if not m:
        sys.exit(f"mironet: history wants a product URL (…+dp<id>/), got {url!r}")
    data = get_json(f"{BASE}/Productdetail/axHistoryPrice/{m[1]}/{0 if days == 30 else 1}",
                    headers={"Referer": url, "X-Requested-With": "XMLHttpRequest",
                             "Accept": "application/json, text/javascript, */*; q=0.01"})
    if not data:
        sys.exit("mironet: empty price history")
    print(json.dumps({"id": m[1], "days": days, "points": len(data), "url": url}, ensure_ascii=False))
    for key in sorted(data):
        print(json.dumps({"date": f"{key[:4]}-{key[4:6]}-{key[6:]}", "price": data[key]["price"]}))


def filters(url):
    _, soup = fetch(filterable(url))
    for blk in soup.select(".PFBox [data-param]"):
        param = blk.get("data-param", "").removesuffix("[]")
        boxes = blk.select("label.PFIVitem")
        title = text(blk, ".PFIVsubtitle") or text(blk, ".PFIVleftsubtitle") or blk.get("data-ptitle")
        if param in {"pn0", "pn1"} or not boxes:
            continue  # price and text search have their own options; sliders are browser-only
        values = []
        for lab in boxes:
            box = lab.select_one("input[type=checkbox]")
            count = re.sub(r"\D", "", text(lab, ".PFIVIpocet") or "")
            # The form's own value, verbatim: "Jen nové" is " Jen nové" and matches only with the space.
            values.append({"value": box.get("value") if box else lab.get("data-origval"),
                           "count": int(count) if count else None,
                           "disabled": "disabled" in (lab.get("class") or [])})
        print(json.dumps({"param": param, "title": title, "values": values}, ensure_ascii=False))


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # piping into head must not traceback
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("search", "list"):
        p = sub.add_parser(name)
        p.add_argument("arg", nargs="+", metavar="QUERY" if name == "search" else "URL")
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--pages", default="1", help="how many pages to read, or 'all'")
        p.add_argument("--sort", choices=list(SORTS), help="the site's sort, applied before paging")
        p.add_argument("--stock", action="store_true", help="add stock lines (one request per page)")
        if name == "list":
            p.add_argument("--q", help="keyword inside the category (EXPT)")
            p.add_argument("--filter", action="append", default=[], metavar="pnID=VALUE",
                           help="facet value from `filters`, repeatable")
            p.add_argument("--min", type=int, help="price from, Kč")
            p.add_argument("--max", type=int, help="price to, Kč")
    f = sub.add_parser("filters")
    f.add_argument("url")
    st = sub.add_parser("stores")
    st.add_argument("code", help="order code (`code` in list/search rows)")
    h = sub.add_parser("history")
    h.add_argument("url", help="product URL, …+dp<id>/")
    h.add_argument("--days", type=int, choices=[30, 180], default=180)
    a = ap.parse_args()
    if a.cmd == "filters":
        return filters(a.url)
    if a.cmd == "stores":
        return stores(a.code)
    if a.cmd == "history":
        return history(a.url, a.days)
    sort = {"sort": SORTS[a.sort]} if a.sort else {}
    pages = "all" if a.pages == "all" else int(a.pages)
    if a.cmd == "search":
        url = with_params(f"{BASE}/ProductList/showSearch", {"EXPF": " ".join(a.arg), **sort})
        found = read_pages(url, a.page, pages, a.stock, lambda s, u: {"categories": search_categories(s, u)})
    else:
        url, extra = " ".join(a.arg), {}
        if a.q:
            extra["EXPT"] = a.q
        if a.min is not None:
            extra["fPF"] = str(a.min)
        if a.max is not None:
            extra["fPT"] = str(a.max)
        for item in a.filter:
            key, sep, value = item.partition("=")
            if not sep:
                sys.exit(f"mironet: --filter wants pnID=VALUE, got {item!r}")
            extra.setdefault(f"{key.removesuffix('[]')}[]", []).append(value)
        # with_params also re-encodes the raw space search puts in its ?EXPT= category links
        url = with_params(filterable(url) if extra else url, {**extra, **sort})
        found = read_pages(url, a.page, pages, a.stock)
    if not found:
        sys.exit("mironet: no products (#productContainer div.item_b) - nothing matched, or the layout changed")
    emit(found)


if __name__ == "__main__":
    main()
