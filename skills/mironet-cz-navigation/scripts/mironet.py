"""Headless mironet.cz reader. Prints JSON lines: a summary line, then one line per row.

  mironet.py search QUERY [--page N] [--pages N|all]
  mironet.py list URL [--q WORDS] [--filter pnID=VALUE ...] [--min N] [--max N] [--page N] [--pages N|all]
  mironet.py filters URL          the facets of a category: pnID, title, values with counts

Run: uv run --with beautifulsoup4 python -I mironet.py ...
Listings and search answer plain HTTP. Product pages do not (they redirect to an
"Ověřte, že nejste robot" check), and stock is filled in by JavaScript, so both are read
in a browser with mironet-browser.js. robots.txt disallows ?sort=, so this script never
sends it; `--sort` orders the rows it collected instead.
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
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "cs-CZ,cs;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            final = r.geturl()
            html = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        sys.exit(f"mironet: HTTP {e.code} for {url}")
    if "/altcha/" in final:
        sys.exit(f"mironet: bot check (altcha) on {url} - product pages are browser-only, use mironet-browser.js")
    return final, BeautifulSoup(html, "html.parser")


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
        })
    return out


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


def read_pages(url, page, pages, summary_extra=None):
    """Print the summary of the first page read, then rows of `pages` pages from `page` on."""
    collected, n, last = [], 0, None
    while True:
        final, soup = fetch(with_params(url, {"PgID": str(page)}) if page > 1 else url)
        found = rows(soup, final)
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


def emit(collected, sort):
    if sort:
        priced = [r for r in collected if r["price"] is not None]
        priced.sort(key=lambda r: r["price"], reverse=sort == "priciest")
        collected = priced + [r for r in collected if r["price"] is None]
    for r in collected:
        print(json.dumps(r, ensure_ascii=False))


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
        p.add_argument("--sort", choices=["cheapest", "priciest"], help="order the collected rows locally")
        if name == "list":
            p.add_argument("--q", help="keyword inside the category (EXPT)")
            p.add_argument("--filter", action="append", default=[], metavar="pnID=VALUE",
                           help="facet value from `filters`, repeatable")
            p.add_argument("--min", type=int, help="price from, Kč")
            p.add_argument("--max", type=int, help="price to, Kč")
    f = sub.add_parser("filters")
    f.add_argument("url")
    a = ap.parse_args()
    if a.cmd == "filters":
        return filters(a.url)
    pages = "all" if a.pages == "all" else int(a.pages)
    if a.cmd == "search":
        url = with_params(f"{BASE}/ProductList/showSearch", {"EXPF": " ".join(a.arg)})
        found = read_pages(url, a.page, pages, lambda s, u: {"categories": search_categories(s, u)})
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
        url = with_params(filterable(url) if extra else url, extra)
        found = read_pages(url, a.page, pages)
    if not found:
        sys.exit("mironet: no products (#productContainer div.item_b) - nothing matched, or the layout changed")
    emit(found, a.sort)


if __name__ == "__main__":
    main()
