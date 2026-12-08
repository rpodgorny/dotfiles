---
name: bauhaus-cz-navigation
description: bauhaus.cz (DIY, home and garden chain) — search and category listings, filter by brand, price and parameters, page through them, read product detail (sale vs earlier price, unit price, rating) and stock per store with the shelf location, headless. Use when the user names Bauhaus or bauhaus.cz, or asks what something costs or whether it is in stock at Bauhaus.
---

# bauhaus.cz

Czech arm of the German DIY chain: nine stores ("odborná centra"), three of them in the
Prague area, plus an e-shop. One price per product; the work is finding the right
product, then reading its price and **where it is in stock** correctly. Many items sell
only in stores, so store stock is usually the answer that matters. For the cross-shop
picture, follow up on zbozi.cz (`zbozi-cz-navigation`).

Everything runs **headless** on the site's own frontend APIs over plain HTTP.
[`scripts/bauhaus.py`](scripts/bauhaus.py) needs only the Python standard library:
```
python3 -I <this skill's base directory>/scripts/bauhaus.py search světelný řetěz [--sort cheapest|priciest|newest] \
    [--brand Emos] [--min 100] [--max 500] [--store cestlice] [--pages 2|all]
python3 -I <base>/scripts/bauhaus.py filters <category URL>
python3 -I <base>/scripts/bauhaus.py list <category URL> [--brand "Bosch Professional"] \
    [--filter "atributy_365_napajeni=bateriové"] [--min N] [--max N] [--sort …] [--store cestlice] [--pages all]
python3 -I <base>/scripts/bauhaus.py product <product URL or artikl number> [--store cestlice]
python3 -I <base>/scripts/bauhaus.py stores
```
Each listing prints a summary line (`total`, `pages`; `search` adds the `categories` its
hits fall into, with their list URLs, and the `brands`), then one JSON line per product:
name, sku, price, `was` when discounted, spec, `online`, store count (`stores` /
`stores_in_stock`), rating with review count, URL. `--store` adds that store's
`store_qty`. `product` adds every store's quantity with the shelf ("Regál", "Místo"),
unit and tier prices, warranty, labels and box contents. `--store` takes a slug, the
warehouse code or part of the name, diacritics optional (`pankrac`, `884`).

Pass the script path literally, one command per call: a shell variable or a loop around
it hides what runs from the permission rules of whatever runs you.

If plain HTTP ever stops answering, open the product page in browser automation, decline
cookies (the **všechny zamítnout.** link in the cookie dialog), and run
[`scripts/bauhaus-browser.js`](scripts/bauhaus-browser.js) through the tool's "evaluate
in page" call; it returns the `product` fields from the page's own state. With
playwright-cli: `playwright-cli --raw eval "$(cat <base>/scripts/bauhaus-browser.js)"`.

URLs, the API endpoints and their fields, store codes and the Czech
labels are in [`references/site.md`](references/site.md).

## The pass

1. **Search.** `search` the user's term, then once more spelled differently (split
   compound, no diacritics; see Traps). Read `categories` in the summary: each carries the
   URLs to `list`.
2. **Narrow in the category.** `list` the category that fits. `filters` prints its facets
   with the exact values; pass them as `--filter CODE=VALUE` or `--brand`, and a budget as
   `--min`/`--max`. Read every page (`--pages all`) while `pages` is small, about 5; past
   that, narrow further instead of paging on.
3. **Order.** `--sort cheapest|priciest|newest` sorts on the server, across all pages.
4. **Detail and stock.** `product` each candidate that could win, with `--store` for the
   store the user would go to. Read `stores` for the full picture.
5. **Pickup.** The user lives in **Praha-Háje (PSČ 149 00)**. Nearest: **Čestlice**
   (`cestlice`, 884, 4.6 km, D1 exit 6 Průhonice), then **Praha 4, Pankrác**
   (`prahapankrac`, 883, 6.3 km, Budějovická 409/1a); **Praha 8, Dolní Chabry** (882) is
   12.7 km off on the far side of the city. Check both near ones; quote the quantity and
   shelf. `stores` gives opening hours.
6. **Report** name, price, earlier price and discount when discounted, unit price where it
   applies, `online` (can it be delivered), quantity in the nearby stores with the shelf,
   rating with its count, artikl number, and URL.

**Done when** each product presented has a `product` read behind it with the Čestlice and
Pankrác quantities (or the store the user named), and each listing either reached its last
page or says how many it left unread.

## Traps

- **Search is spelling-sensitive.** `akušroubovák` found 94, `aku šroubovák` 199,
  `akusroubovak` 93; `světelný řetěz` 268, `svetelny retez` 250. Run two spellings, or go
  to the category: the category **Aku šroubováky a Aku vrtačky** held 134 in-stock items
  against the search's 94.
- **"Nedostupné online" is not "unavailable".** The Bosch Professional GO 3 read
  Nedostupné online (cannot be delivered) while six stores held it, Čestlice 5. The
  reverse happens too: a Tween Light chain labelled **Pouze online** was in no store. Report
  delivery and store stock separately.
- **A shelf is not stock.** `position_in_store_array` lists a shelf for stores holding zero:
  the GO 3 has Regál 103 at Pankrác with 0 there. The script prints `shelf` per store only
  where `qty > 0`; with `--store` it prints the shelf regardless, so read `qty` first.
- **Store stock is as of 7:00 today.** The pop-up says so ("Poslední aktualizace skladu
  dnes 7:00 … se může stát, že se zboží během dnešního dne vyprodalo"). For a last unit or
  two, tell the user to reserve (**Rezervovat na prodejně**) or call the store.
- **The earlier price is `history_min_price`, not `regular_price`.** On the GO 3
  `regular_price` was 1 500, the same as the price; the page's struck-through 1 959 and
  "Ušetříte 23%" are `history_min_price.min_price` and `.percentage_discount`. The script
  reads it as `was`.
- **The stored unit price can be stale.** Knauf BP 2 (30 kg) costs 99 Kč, yet
  `prepoctenacena` says 3.97 Kč/kg, which is 119/30; the product page shows no per-kg price
  for it. When ranking by unit price, divide the price by the pack size from `spec` yourself.
- **Brand data has holes.** 56 of 109 Světelné řetězy carry `manufacturer: 0` (`filters`
  prints them as `unset`), and so does the **Wiha** Aku šroubovák speedE II, brand in its
  name; Prefixbox then omits `brand`. `--brand Wiha` misses it. Filter on brand only when
  the user asked for one, and then also scan names in the unfiltered list.
- **Catalog prices come without VAT.** `price`, `final_price` and the `final_price` range
  filter are net; the proxy adds `*_incl_tax`, and only when `price` and `tax_class_id` are
  in the `_source` list. Without them the gross prices came back `null`.
- **The page count is in-stock only.** The category doc's `product_count` (328 for aku
  šroubováky) includes items nobody holds; the listing shows 134. Use `total` from `list`.
