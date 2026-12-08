---
name: obi-cz-navigation
description: obi.cz (OBI DIY stores) shopping — search and category listings with brand, price and parameter filters, sorting and paging, product detail (sale and per-unit price, delivery and pickup), and exact stock in each store, headless. Use when the user names OBI or obi.cz, or asks what something costs at OBI or whether an OBI store has it in stock.
---

# obi.cz

Czech arm of the German DIY chain: 32 stores, five of them in Prague, plus an e-shop.
For a DIY chain the question is usually "can I pick it up today, and where": the work is
finding the right product, then reading its price and its **stock per store**. For the
cross-shop picture, follow up on zbozi.cz (`zbozi-cz-navigation`).

Everything runs **headless** on plain HTTP: the site's own frontend reads JSON APIs that
answer without cookies or a bot check. [`scripts/obi.py`](scripts/obi.py) uses the
standard library; only `product` parses HTML and needs BeautifulSoup:
```
python3 -I <this skill's base directory>/scripts/obi.py search aku šroubovák [--pages 3|all] [--sort cheapest|priciest|rating]
python3 -I <base>/scripts/obi.py filters <category URL or id> | --q <query>
python3 -I <base>/scripts/obi.py list <category URL or id> [--brand Bosch] [--filter KEY=VALUE] [--min 500] [--max 3000] \
    [--online] [--store 046 [--in-store]] [--sort cheapest] [--pages all]
python3 -I <base>/scripts/obi.py stock <code> [<code> …] --store 046 --store 014 --store 002
uv run --with beautifulsoup4 python -I <base>/scripts/obi.py product <URL or code> [--store 046] [--near 50.0308,14.5276] [--stores 5]
python3 -I <base>/scripts/obi.py stores [--near 50.0308,14.5276]
```
- `search` and `list` print a summary line (`total`, `pages`, and the `categories` or
  `subcategories` with their ids), then one JSON line per product: name, code, brand,
  `price` (per piece or pack), `unit_price` with `unit`, `was`/`discount`/`promo_period`
  when on sale, `online`, rating with review count, image, URL. With `--store`, rows add
  `store_avail` for that store. Sorting and filters are the site's own, applied before
  paging, so page 1 of `--sort cheapest` is the cheapest of the whole listing.
- `filters` prints each facet as the option to pass: `--brand` names, `--color` keys,
  and ready `--filter` keys with their values or numeric range (`MIN~MAX`).
- `stock` gives exact pieces per store for many codes, one request each.
- `product` prints the detail (price, earlier price, delivery and pickup lines, e-shop
  stock, rating, parameters), then one line per store holding stock, nearest first with
  `--near`.

The user lives in **Praha-Háje (PSČ 149 00)**; `--near 50.0308,14.5276` is metro Háje.
Nearest stores: **046 Praha - Roztyly** (3.6 km, Tomíčkova 9), **014 Praha - Štěrboholy**
(4.9 km), **002 Praha - Modřany** (7.2 km); then 004 Prosek, 003 Ruzyně.

Pass the script path literally, one command per call: a shell variable or a loop around
it hides what runs from the permission rules of whatever runs you. The script spaces its
requests 1 s apart.

URLs, API endpoints and fields, selectors, and the Czech labels are in
[`references/site.md`](references/site.md). A browser is only a fallback if the APIs
change: open the page, decline the cookie banner (**Odmítnutí**), and read the rendered
page.

## The pass

1. **Search.** `search` the user's term, with compound words split as well
   (`aku šroubovák`, see Traps). Read `categories` in the summary for the category the
   hits belong to.
2. **Narrow in the category.** `list` that category id; `filters` first for the facet
   keys, then `--brand`, `--filter`, `--min`/`--max`, and `--sort cheapest` when price
   decides. Read every page (`--pages all`) while `pages` is about 5 or fewer; past that,
   narrow further instead of paging on.
3. **Stock nearby.** `stock` the candidates with `--store 046 --store 014 --store 002`
   (Roztyly, Štěrboholy, Modřany), or list a category with `--store 046 --in-store` to
   see only what Roztyly holds.
4. **Detail.** `product` each candidate that could win, with `--store 046 --near
   50.0308,14.5276 --stores 5`: price, earlier price, delivery (`Dodací lhůta 2-3
   pracovní dny`), pickup (`Připraveno k vyzvednutí do 2 hod`), e-shop stock, and the
   nearest stores holding it.
5. **Report** name, price (and per-unit price where it matters), earlier price when
   discounted, how to get it (delivery yes/no, which store has how many), rating with its
   count, order code, and URL.

**Done when** each product presented has a `product` read behind it with its store stock,
and each listing either reached its last page or says how many it left unread.

## Traps

- **Compound words find almost nothing.** `akušroubovák` returns 2 products (an angle
  adapter and a bit set); `aku šroubovák` returns 330, `akumulátorový šroubovák` 273.
  When a search comes back thin, split the word or try the long form before concluding
  OBI does not sell it.
- **Cheapest-first floats accessories.** `aku šroubovák --sort cheapest` opens with Spax
  bits at 59 Kč and Fischer wall plugs. Sort inside the product's own category
  (`list 1169` for cordless drills) instead of sorting the search.
- **Choosing a store hides products.** `světelný řetěz` has 728 hits without a store and
  325 with `--store 046`; category 2094 drops from 406 to 195. With a store chosen, the
  listing keeps only what is online or at that store. Search without `--store` to see
  the range, then check stock with `stock` or `product`.
- **Much of the range is store-only.** Category 1169 (cordless drills) lists 202
  products, of which 63 can be ordered online. A product with `online:
  NICHT_BESTELLBAR` can still sit in a store: the MAGG angle adapter (6899041) has no
  delivery and one piece, in Karlovy Vary.
- **Missing store means zero.** The stock API lists only stores holding stock, so
  `product` prints only those; ask `stock --store NNN` to see a zero. The product page
  blurs small counts (`méně než 3 výrobků skladem`) where the API says 1.
- **Area goods are priced per m², sold per pack.** Dlažba RIMINI (7061849) shows
  349 Kč / m² (was 449); the pack costs 502.56 Kč (was 646.56). `price` is the pack,
  `unit_price`/`unit` the m² figure, in both listing and detail.
- **The brand field is unreliable.** Dulux Classic White 10 l (5699095) carries brand
  `ABB`; Bosch is split into `Bosch`, `Bosch PRO` and `Bosch Professional`. Pass every
  spelling to `--brand`, and check names, not just the brand, before ranking.
- **Parameters come without units.** `Celková délka: 2300` on the 20 m light chain is cm
  (the highlights say 23 m). The unit is in `filters` (`unit`), not in `params`.
