---
name: heureka-cz-navigation
description: heureka.cz price comparison — search, sort and page the results, then read every shop's offer on the product page, headless. Use when the user names Heureka or heureka.cz, or to cross-check a zbozi.cz or Alza price against more shops on the Czech market.
---

# heureka.cz

The biggest Czech price-comparison site. Its shop list overlaps with zbozi.cz but is not
the same, so the two together find offers either one alone misses. For a full market
sweep, run the `zbozi-cz-navigation` sweep and use Heureka to cross-check the winners.

Heureka blocks plain HTTP clients with a 403. [`scripts/heureka.py`](scripts/heureka.py)
gets through with `curl_cffi` and a Chrome TLS fingerprint:
```
S=<this skill's base directory>/scripts/heureka.py
uv run --with curl_cffi --with beautifulsoup4 python -I $S search raspberry pi 5 [--page 2] [--sort cheapest|priciest|reviews]
uv run --with curl_cffi --with beautifulsoup4 python -I $S product https://<category>.heureka.cz/<slug>/
```
The auto-mode permission classifier may refuse `curl_cffi` as bot-protection evasion. If
it does, tell the user and let them approve it; do not hunt for another bypass.

URLs, the two card layouts, the offer-row markup and the Czech labels are in
[`references/site.md`](references/site.md).

## The pass

1. **Search.** Run the user's term, 24 cards a page. The first output line says how many
   pages there are. Each card gives the low end of the price range and the shop count.
2. **Narrow.** Cards whose URL sits on a category subdomain
   (`zakladni-desky.heureka.cz/...`) are compared products; a card whose `shops` reads
   `v <ShopName>` and whose URL is `/exit-click-web?...` is one shop's listing with no
   comparison page. Prefer the compared products.
3. **Product page.** Open each candidate that could win. `product` prints a summary
   (price range, offer count, rating, parameters) and then **every** offer: shop, price,
   delivery, availability, and the **Do obchodu** link.
4. **Rank** on price plus delivery when the user cares about the total, and report the
   shop, both amounts, availability and the link.

**Done when** each product presented has its product page read, and the search either
reached its last page or says how many it left unread.

## Traps

- **JSON-LD offers are incomplete.** The page's `AggregateOffer` reports `lowPrice` 4 545
  but its offer list starts at 4 721.84, because the **Koupit přes Heureku** offer (buy
  through Heureka's own checkout) is left out, and it is often the cheapest. Read the
  offer rows, which `product` does; `via_heureka: true` marks that offer.
- **Offer rows are not sorted by price.** 3 378 sat above 3 348. Sort yourself.
- **Two card layouts.** Heureka serves its listing in two layouts (CSS-module classes
  `Product-module_c-product__*` and `ProductCardV2-module_c-product-card__*`), varying per
  request and per sort. A parser that knows one comes back with empty rows on the other.
  The script handles both and exits with an error when it parses nothing.
- **Price sorting floats accessories,** as on zbozi.cz: `--sort cheapest` for a board
  brings power supplies and cases first. Sort only inside a narrow query, or rank
  yourself.
- **Categories are odd.** Power supplies for a Raspberry Pi turned up under
  `rozsirene-zaruky.heureka.cz` (extended warranties). Do not filter on category alone.
- **Prices in JSON-LD can carry hellers** (`4721.84`) while the page shows `4 722 Kč`.
