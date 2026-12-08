---
name: hornbach-cz-navigation
description: hornbach.cz DIY shopping — search and category listings with filters, sort and paging, product detail (price, per-unit and quantity prices, rating, online availability) and stock in each Hornbach store, headless. Use when the user names Hornbach or hornbach.cz, or asks what something costs or whether it is in stock at Hornbach, or in a DIY store near them.
---

# hornbach.cz

German DIY chain with ten Czech stores, four of them around Prague. One shop, one price
per product (Hornbach runs "trvale nízké ceny", everyday low prices, so struck-through
sale prices are rare); the work is finding the right product, then reading **which store
has how many on the shelf**. For the cross-shop picture, follow up on zbozi.cz
(`zbozi-cz-navigation`).

Everything the pass needs answers plain HTTP: each page carries its data as JSON in the
HTML. [`scripts/hornbach.py`](scripts/hornbach.py) needs only the Python standard library:
```
python3 -I <this skill's base directory>/scripts/hornbach.py search aku šroubovák [--pages 3|all] [--sort cheapest]
python3 -I <base>/scripts/hornbach.py list <category URL> [--filter brand=DeWalt] [--filter "dsall=dostupné v prodejně"] \
    [--min 1000] [--max 4000] [--sort cheapest|priciest|rating|relevance] [--pages all] [--store 668]
python3 -I <base>/scripts/hornbach.py filters <listing URL>
python3 -I <base>/scripts/hornbach.py product <product URL> [--stores prague|all|668,660]
python3 -I <base>/scripts/hornbach.py stores
```
- `search` and `list` print a summary line (`total`, `pages`, `kind`, `redirected`, the
  `category` a search landed in and its `subcategories`, the `store` the store columns
  refer to), then one JSON line per product: name, brand, id, price and `unit`,
  `unit_price`, `volume_prices`, rating, `online`, `reserve`, marketplace `seller`, URL.
  72 rows a page; the sort is the site's own.
- `product` prints the detail, then one stock line per store: `stock`
  (`31 ks okamžitě k dispozici`), `in_stock`, `reservable`, `pickup`, `aisle`.
  `--stores prague` (default) reads 668 Čestlice, 660 Černý Most, 669 Velká Chuchle and
  663 Řepy. The first store gets the full line (reserve status, aisle) from its product
  page; the rest come from one request for all stores, with `stock` and `in_stock` only.
- `filters` prints each facet's URL parameter, title, and its values with counts
  (`f.ec_brand`: `Konstsmide` 31, …), ready for `--filter`.

Pass the script path literally, one command per call: a shell variable or a loop around
it hides what runs from the permission rules of whatever runs you.

**Browser path**, only if plain HTTP starts getting the "Client Challenge" page (the
script says so). Open the page with browser automation (headless works),
click **Použít jen nutné cookies** in the "Chráníme vaše soukromí" dialog, then run
[`scripts/hornbach-browser.js`](scripts/hornbach-browser.js) through the tool's
"evaluate in page" call. On a listing it opens **Všechny filtry** and returns every facet
with its parameter and values with counts; on a product page it opens **Zkontrolovat
dostupnost v nejbližší prodejně** and returns the detail plus stock in all ten stores.
With playwright-cli: `playwright-cli --raw eval "$(cat <base>/scripts/hornbach-browser.js)"`.

URL parameters, the JSON fields, the store ids, selectors and the Czech labels are in
[`references/site.md`](references/site.md).

## The pass

1. **Search.** `search` the user's term, written as words (`aku šroubovák`, not
   `akušroubovák`). Read the summary: `redirected: true` means the term matched a
   category name and the site jumped into that category; `subcategories` then lists
   where else to look.
2. **Narrow in the category.** `list` the category that fits, with `--filter` for brand
   or specs, `--min`/`--max` for a budget. Facet ids and values come from `filters` on the
   same URL. Read every page (`--pages all`) while `pages` is
   small, about 5; past that, narrow further.
3. **Order.** `--sort cheapest` or `rating` server-side. Compare `unit_price` (per m, m²,
   piece) when pack sizes differ, and `volume_prices` when the user buys several.
4. **Detail and stock.** `product` each candidate that could win. Read `online` and
   `delivery` for home delivery, and the stock lines for the stores.
5. **Pickup.** The user lives in **Praha-Háje (PSČ 149 00)**. The nearest store is
   **668 Čestlice** (Lipová 281, just past the south-east city edge), then 660 Černý Most
   and 669 Velká Chuchle; 663 Řepy is across town. The default `--stores prague` covers
   all four. To list only what one store holds, `list`/`search` with
   `--store 668 --filter "dsall=dostupné v prodejně"`.
6. **Report** name, price with unit (and per-unit or quantity price where it matters),
   rating with its count, online availability with delivery time, stock per Prague store
   with the aisle, whether it can be reserved, order number (`id`), and URL.

**Done when** each product presented has a `product` read behind it with stock for the
stores the user can reach, and each listing either reached its last page or says how
many it left unread.

## Traps

- **"Nelze rezervovat" is not "out of stock".** The LED chain 12087510 read
  `Nelze rezervovat` (cannot be reserved) in every listing, yet its product page showed
  `31 ks okamžitě k dispozici` at Čestlice and 68 at Velká Chuchle. Listing rows carry
  only the reserve status; stock comes from `product`. Seasonal goods (Christmas lights)
  are often walk-in only.
- **One spelling, two result sets.** `akušroubovák` redirected to "Aku šroubováky do 12V",
  4 products; `aku šroubovák` returned 486. Search the words separately, and check
  `redirected` and `total` before concluding that Hornbach has little.
- **Facet ids differ between search and category.** Brand is `f.ec_brand` on `/s/` and
  `f.brand` on `/c/`; "new" is `f.hb_product_ts` against `f.fnew`; attributes are
  `f.co_att_*` against `f.fix*`. A search that redirected to a category takes the
  category's ids. Take ids from `filters` on the URL you will filter.
- **The store follows a cookie, and a wrong id is silent.** Without `hbMarketCookie`
  everything (stock, `dostupné v prodejně`, reserve status) is for 669 Velká Chuchle; an
  unknown id also falls back to 669 with no error. The script checks the store it got and
  stops on a mismatch; name the store with every stock figure.
- **Distances in the store dialog are from the selected store,** not from the user: with
  Velká Chuchle selected, Řepy shows 9.9 km and Čestlice 13.5 km, although from Háje
  Čestlice is the nearest.
- **Price sort floats accessories.** `aku šroubovák --sort cheapest` opened with a filter
  for a cordless vacuum, and limited to in-store stock with a 189 Kč LED torch; `světelný řetěz` cheapest-first had suction cups in 4th place. Sort inside
  a narrow category, or check each name against the request before ranking.
- **A search can land on an info page.** `akce` redirected to `/sluzby/trvale-nizke-ceny/`
  with no listing; the script exits naming the URL.
- **The HTML "Další strana" link says `pageSize=36`** while the page shows 72 rows.
  Mixing the two skips or repeats rows; the script pages with `page=N` alone.
- **Marketplace products** (`seller` set, e.g. `TK Gruppe CZ`) ship from the seller in
  2–4 working days and have no store stock at all; say who sells it.
