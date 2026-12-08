---
name: mironet-cz-navigation
description: mironet.cz shopping — search and category listings, filter by brand, price, condition and store stock, sort and page them, read stock per store and price history headless, and product detail (warranty) in a browser. Use when the user names Mironet or mironet.cz, or asks what something costs or whether it is in stock at Mironet.
---

# mironet.cz

Czech computer and electronics shop with its own stores (Praha 4 Chodov head office,
Nupaky, Invalidovna, Brno, Plzeň, Kladno …). One shop, one price per product: the work
is finding the right product, then reading its price and stock correctly. For the
cross-shop picture, follow up on zbozi.cz (`zbozi-cz-navigation`); for the same item at
Alza, `alza-cz-navigation`.

The site splits in two, and so does this skill:

- **Listings, stock and price history are headless.** Search and category pages, the
  stock service the pages call (`sklad.mironet.cz`) and the price-history endpoint answer
  plain HTTP. [`scripts/mironet.py`](scripts/mironet.py) needs only BeautifulSoup:
  ```
  uv run --with beautifulsoup4 python -I <this skill's base directory>/scripts/mironet.py search raspberry pi 5 [--sort cheapest] [--stock] [--pages 3|all]
  uv run --with beautifulsoup4 python -I <base>/scripts/mironet.py filters <category URL>
  uv run --with beautifulsoup4 python -I <base>/scripts/mironet.py list <category URL> [--q sony] [--filter pn4293=SONY] \
      [--filter "pn10658= Jen nové"] [--min 2000] [--max 6000] [--pages all] \
      [--sort top|cheapest|priciest|name|newest|discount] [--stock]
  uv run --with beautifulsoup4 python -I <base>/scripts/mironet.py stores <order code>
  uv run --with beautifulsoup4 python -I <base>/scripts/mironet.py history <product URL> [--days 30|180]
  ```
  `search` and `list` print a summary line (`total`, `pages`; `search` adds the
  `categories` its hits fall into), then one JSON line per product: name, code, price,
  `was` and `discount` when discounted, condition, badges, image, URL, and with `--stock`
  the `stock` and `stock_qty` lines and `sold_out`. `--sort` is the site's own sort, so
  page 1 of `--sort cheapest` is the cheapest of the whole listing. `stores` prints one
  line per store (`availability`: `1 ks - ihned`, `zítra`, `11. 12.`; `now` when it is
  on the shelf); `history` a summary, then one `date`, `price` line per change.
- **Product detail needs a browser.** Product pages answer plain HTTP with a "prove you
  are not a robot" check; the script stops there and so does this skill headless. For
  warranty, the sale note and P/N, open the page in browser automation (it loads normally
  there), decline the cookie bar (**Odmítnout vše**), wait a second or two, then run
  [`scripts/mironet-browser.js`](scripts/mironet-browser.js) through the tool's
  "evaluate in page" call. With playwright-cli:
  `playwright-cli --raw eval "$(cat <base>/scripts/mironet-browser.js)"`.

Pass the script path literally, one command per call: a shell variable or a loop around
it hides what runs from the permission rules of whatever runs you.

URL patterns, the filter parameters, selectors, stock wording and the Czech labels are in
[`references/site.md`](references/site.md).

## The pass

1. **Search.** `search` the user's term. Read the `categories` in the summary: the
   `with_query` ones are the category plus the term, ready for `list`.
2. **Narrow in the category.** `list` the right category with `--q` for the term,
   `--filter` for brand or condition (`filters` prints the facet ids and the exact
   values), `--min`/`--max` for a budget. Read every page (`--pages all`) while `pages`
   is small, about 5; past that, narrow further instead of paging on.
3. **Order and stock.** `--sort cheapest` (or `priciest`, `newest`, `discount`) for the
   order the user cares about, `--stock` for where and by when: `stock` (headline),
   `stock_qty` (how many, and whether at the supplier).
4. **Pickup**, when the user wants to collect in person: `stores <code>` for each
   candidate. The user lives in **Praha-Háje (PSČ 149 00)**, two metro stops from the
   **Praha 4 Chodov** head-office store; to list only what Chodov holds,
   `--filter "pn6227=Praha 4-Chodov"`.
5. **Price check**, when the user asks whether a price is good or a discount real:
   `history <product URL>`.
6. **Detail.** For the product you recommend, read warranty and the sale note in the
   browser.
7. **Report** name, price, earlier price when discounted, stock line with delivery date
   or store, condition with warranty, order code, and URL.

**Done when** each product presented has its stock read, each recommended one its
browser detail, and each listing either reached its last page or says how many it left
unread.

## Traps

- **An exact order code as the search term redirects to the product page,** and so to
  the bot check: the script stops with "bot check". Find the product by name, or `list`
  its category with `--q`.
- **Filters on the wrong URL are ignored silently.** `EXPT`, `pn…[]`, `fPF` and `fPT` only
  work on the `+fc<id>/` form of a category; on `+c<id>/` the count stays at the category
  total. The script converts; a hand-built URL has to.
- **Filter values are matched byte for byte.** "Jen nové" is sent as `" Jen nové"`
  with a leading space and returns 0 products without it. Copy values from `filters`
  as printed, quoted.
- **Keyword matching is loose.** `EXPT=sony` in headphones returned a Dark Project headset
  among the Sony ones; `raspberry pi 5` returns coolers and power adapters too. Check
  each name against the request before ranking.
- **Sold out looks like nothing.** A sold-out product page has no stock line and no
  JSON-LD availability, only a **Produkt je vyprodaný - na dotaz** button; the reader
  reports `sold_out: true`. Stock blocks elsewhere on that page belong to carousel
  products, so a hand-written selector over the page grabs another product's stock.
- **`u dodavatele` changes the date.** `Skladem u dodavatele 5+ kusů` is the supplier's
  stock: `Doručíme - 15. 12.` against 8. 12. for warehouse stock. Quote the date.
- **The JSON-LD price is the price paid** (unlike Alza, where it is the regular price);
  the earlier price is `.product_oldprice`, defined as the 30-day low before the
  promotion started.
- **Returned stock is a separate product.** `Rozbaleno - …` (opened), `Bazar - …` (used)
  and `Repasovaný` items have their own code, price and stock. Look for them
  (`--filter pn10658=Rozbaleno`) before saying something is sold out, and say which one
  you are quoting.
- **`Ihned na N prodejnách` counts every store, Chodov or not.** A product "on the
  shelf in 1 store" may be in Nupaky only; `stores` names it.
- **No star ratings.** Mironet shows no review scores; the **Poradna** tab is a Q&A
  forum. For a rating, take it from zbozi.cz or the maker.
- **Black Friday and similar badges** come and go with the season; read prices from the
  price elements, not from badge text.
