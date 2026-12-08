"""Headless bazos.cz reader. Prints JSON lines: a summary line, then one line per ad.

  bazos.py search [QUERY] [--section S] [--category C] [--min N] [--max N]
                          [--psc PSC --radius KM] [--sort newest|cheapest|priciest|views] [--page N]
                                    QUERY may be empty: a category or section filtered
                                    by place, price and sort alone
  bazos.py list URL [--page N]      category or section listing, newest first, unfiltered
  bazos.py categories SECTION       the categories of one section (elektro, pc, ...)
  bazos.py ad URL                   one ad: price, date, place, views, description, photos

Run: uv run --with beautifulsoup4 python -I bazos.py ...
Bazos serves plain HTTP without a challenge: search, its filters and sort included.
"""
import argparse
import json
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup

PER_PAGE = 40
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SORTS = {"newest": "", "cheapest": "1", "priciest": "2", "views": "3"}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "cs-CZ,cs;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.geturl(), BeautifulSoup(r.read().decode("utf-8", "replace"), "html.parser")
    except urllib.error.HTTPError as e:
        if e.code == 404 and re.search(r"/\d+/(\?|$)", url):
            sys.exit(f"bazos: HTTP 404, page past the last one: {url}")
        if e.code == 410:
            sys.exit(f"bazos: HTTP 410, the ad was deleted or expired: {url}")
        sys.exit(f"bazos: HTTP {e.code} for {url}")


def text(el, sel):
    found = el.select_one(sel)
    return found.get_text(" ", strip=True) if found else None


def price(raw):
    """'8 900 Kč' -> 8900. 'V textu', 'Dohodou', 'Nabídněte' -> None (keep the raw text)."""
    if not raw or "Kč" not in raw:
        return None
    digits = re.sub(r"\D", "", raw)
    return int(digits) if digits else None


def date(raw):
    m = re.search(r"\[(\d{1,2})\.(\d{1,2})\.\s*(\d{4})\]", raw or "")
    return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}" if m else None


def place(el):
    """'Praha 9<br>198 00' -> ('Praha 9', '198 00')."""
    if not el:
        return None, None
    parts = [s.strip() for s in el.stripped_strings]
    psc = next((p for p in parts if re.fullmatch(r"\d{3} ?\d{2}", p)), None)
    town = " ".join(p for p in parts if p != psc) or None
    return town, psc


def listing(url):
    final, soup = fetch(url)
    head = text(soup, ".listainzerat") or ""
    m = re.search(r"Zobrazeno\s+(\d+)-(\d+)\s+inzerát\w*\s+z\s+([\d\s]+)", head)
    total = int(re.sub(r"\D", "", m[3])) if m else None
    items = soup.select("div.inzeraty")
    print(json.dumps({
        "page_url": final,
        "shown": f"{m[1]}-{m[2]}" if m else None,
        "total": total,
        "pages": -(-total // PER_PAGE) if total else None,
    }, ensure_ascii=False))
    for it in items:
        a = it.select_one("h2.nadpis a")
        if not a:
            continue
        href = urljoin(final, a["href"])
        raw_price = text(it, ".inzeratycena")
        town, psc = place(it.select_one(".inzeratylok"))
        views = re.sub(r"\D", "", text(it, ".inzeratyview") or "")
        print(json.dumps({
            "title": a.get_text(strip=True),
            "price": price(raw_price),
            "price_text": raw_price,
            "top": bool(it.select_one(".ztop")),
            "date": date(text(it, ".velikost10")),
            "town": town,
            "psc": psc,
            "views": int(views) if views else None,
            "snippet": (text(it, ".popis") or "")[:200],
            "id": (re.search(r"/inzerat/(\d+)/", href) or [None, None])[1],
            "url": href,
        }, ensure_ascii=False))
    if not items and total and m and int(m[1]) > total:
        sys.exit(f"bazos: page past the last one ({total} ads, {-(-total // PER_PAGE)} pages)")
    if not items and total != 0:
        sys.exit("bazos: no div.inzeraty on the page - layout changed or not a listing")


def offset_path(base, page):
    """Listing pages are /<category>/<offset>/ with offset = (page-1)*40; page 1 has none."""
    base = re.sub(r"/\d+/?$", "/", base.rstrip("/") + "/")
    return base if page <= 1 else f"{base}{(page - 1) * PER_PAGE}/"


def search(a):
    params = {
        "hledat": a.query,
        "hlokalita": a.psc or "",
        "humkreis": a.radius,
        "cenaod": a.min or "",
        "cenado": a.max or "",
        "order": SORTS[a.sort],
    }
    # kitx=ano marks a fresh form submit and resets the offset to page 1, so it is left out.
    if a.section:
        base = f"https://{a.section}.bazos.cz/" + (f"{a.category.strip('/')}/" if a.category else "")
        url = offset_path(base, a.page) + "?" + urlencode(params)
    else:
        if a.category:
            sys.exit("bazos: --category needs --section (categories live on section subdomains)")
        params["rubriky"] = "www"
        if a.page > 1:
            params["crz"] = (a.page - 1) * PER_PAGE
        url = "https://www.bazos.cz/search.php?" + urlencode(params)
    listing(url)


def categories(section):
    final, soup = fetch(f"https://{section}.bazos.cz/")
    seen = set()
    for a in soup.select("a[href]"):
        href = a["href"]
        if re.fullmatch(r"/[a-z0-9-]+/", href) and href not in seen:
            seen.add(href)
            print(json.dumps({"name": a.get_text(strip=True), "url": urljoin(final, href)}, ensure_ascii=False))
    if not seen:
        sys.exit(f"bazos: no categories found on {final}")


def ad(url):
    final, soup = fetch(url)
    title = text(soup, "h1.nadpisdetail")
    if not title:
        sys.exit("bazos: no h1.nadpisdetail - not an ad page, or the layout changed")
    facts = {}
    cell = soup.select_one("td.listadvlevo")
    if cell:
        for row in cell.select("tr"):
            tds = [td.get_text(" ", strip=True) for td in row.select("td")]
            if len(tds) >= 2 and tds[0].endswith(":"):
                facts[tds[0][:-1]] = " ".join(" ".join(tds[1:]).split())
    raw_price = facts.get("Cena")
    views = re.sub(r"\D", "", facts.get("Vidělo", ""))
    head = soup.select_one(".inzeratydetnadpis")
    images = []
    for img in soup.select(".carousel img"):
        src = img.get("data-flickity-lazyload") or img.get("src")
        if src and "/img/" in src and src not in images:
            images.append(src)
    print(json.dumps({
        "title": title,
        "price": price(raw_price),
        "price_text": raw_price,
        "top": bool(head and head.select_one(".ztop")),
        "date": date(text(soup, ".inzeratydetnadpis .velikost10")),
        "location": facts.get("Lokalita"),
        "views": int(views) if views else None,
        "seller": facts.get("Jméno"),
        "category": [x.strip() for x in (text(soup, ".drobky") or "").split(">")][1:-1],
        "description": text(soup, ".popisdetail"),
        "images": images,
        "id": (re.search(r"/inzerat/(\d+)/", final) or [None, None])[1],
        "url": final,
    }, ensure_ascii=False))


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # piping into head must not traceback
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("query", nargs="*", help="words that must all match; empty = everything in scope")
    s.add_argument("--section", help="subdomain: elektro, pc, mobil, dum, auto, ...")
    s.add_argument("--category", help="category slug inside --section, e.g. vysavace")
    s.add_argument("--min", type=int)
    s.add_argument("--max", type=int)
    s.add_argument("--psc", help="postcode or town to search around, e.g. 14900")
    s.add_argument("--radius", type=int, default=25, help="km around --psc (default 25)")
    s.add_argument("--sort", choices=list(SORTS), default="newest")
    s.add_argument("--page", type=int, default=1)
    l = sub.add_parser("list")
    l.add_argument("url")
    l.add_argument("--page", type=int, default=1)
    c = sub.add_parser("categories")
    c.add_argument("section")
    d = sub.add_parser("ad")
    d.add_argument("url")
    a = ap.parse_args()
    if a.cmd == "search":
        a.query = " ".join(a.query)
        search(a)
    elif a.cmd == "list":
        listing(offset_path(a.url.split("?")[0], a.page))
    elif a.cmd == "categories":
        categories(a.section)
    else:
        ad(a.url)
    time.sleep(1)  # keep back-to-back invocations spaced out


if __name__ == "__main__":
    main()
