---
name: baumax-cz-navigation
description: baumax.cz shopping (Czech DIY and furniture chain) — search and category listings, filter by brand, parameters, price and promotion, sort and page them, read product detail (sale vs regular price, per-package price, delivery time) and stock per store, headless. Use when the user names Baumax or baumax.cz, or asks what something costs or whether it is in stock at Baumax.
---

# baumax.cz

Czech DIY, garden and furniture chain with an e-shop and about 23 stores, run by BM ČESKO
s.r.o. of the Polish Merkury Market group. One shop, one price per product: the work is
finding the right product, then reading its price and **store stock** correctly. For the
cross-shop picture, follow up on zbozi.cz (`zbozi-cz-navigation`).

Everything runs **headless** on plain HTTP. [`scripts/baumax.py`](scripts/baumax.py)
needs only BeautifulSoup:
```
uv run --with beautifulsoup4 python -I <this skill's base directory>/scripts/baumax.py search aku šroubovák [--pages 3|all]
uv run --with beautifulsoup4 python -I <base>/scripts/baumax.py filters <category URL>
uv run --with beautifulsoup4 python -I <base>/scripts/baumax.py list <category or search URL> [--q řetěz] \
    [--filter c,254,171,bosch] [--range 425=5-10] [--label akce] [--min 1000] [--max 2500] \
    [--order cheapest|priciest|popular|name|fastest] [--pages all] [--sort cheapest]
uv run --with beautifulsoup4 python -I <base>/scripts/baumax.py product <product URL> [--stores prague|all|none|17,18]
```
`search` and `list` print a summary line (`pages`; search adds `total`, `did_you_mean`
and the `categories` its hits fall into), then one JSON line per product: name, id,
price, unit, `regular` and `prior` price, badges, image, URL. `product` prints the order
code, `package_price`, the promotion dates, `availability`, `delivery` and parameters,
then one stock line per store: `qty` (pieces), `available`. `--stores` picks them: the
three Prague stores by default, `all` for all 23 (about 20 s), or `id_sklepu` values.

If plain HTTP ever stops answering, open the product page in browser automation, decline
the cookie dialog (**Odmítnout všechny**), and run
[`scripts/baumax-browser.js`](scripts/baumax-browser.js) through the tool's "evaluate in
page" call: the same stock lines, from the page itself (`STORES` pattern, default
`/Praha/`). With playwright-cli: `playwright-cli --raw eval "$(cat <base>/scripts/baumax-browser.js)"`.

Pass the script path literally, one command per call: a shell variable or a loop around
it hides what runs from the permission rules of whatever runs you.

URL patterns, the filter syntax, the stock API, selectors and the Czech labels are in
[`references/site.md`](references/site.md).

## The pass

1. **Search.** `search` the user's term. A misspelt or glued term returns nothing but a
   `did_you_mean`; rerun with it. Read `categories` in the summary to find where the
   product really lives.
2. **Narrow in the category.** Search is loose, so move to the category as soon as you
   know it: `list` the category URL with `--q` for a keyword, `--filter` for brand or
   parameters (`filters` prints the values and counts), `--min`/`--max` for a budget,
   `--label akce` for promotions. Read every page (`--pages all`) while `pages` is small,
   about 5; past that, narrow further instead of paging on.
3. **Order.** `--order cheapest` is the site's own price sort and works on categories;
   on a search, `--sort cheapest` orders the collected rows locally.
4. **Detail.** `product` each candidate that could win: price, `regular` and `promo`
   dates when on sale, `package_price` for goods priced per m² or metre, `availability`,
   `delivery`.
5. **Store stock**, when the user wants to buy in person or today: the stock lines of
   `product` for each finalist. The user lives in **Praha-Háje (PSČ 149 00)**; the nearest store is
   **Praha 10 - Michle** (Chodovská 1549/18), then Praha 5 - Stodůlky and Praha 9 -
   Letňany; all three are open daily 8–20. Pickup in any store is free.
6. **Report** name, price with its unit, regular price and promotion end when on sale,
   price per package where it applies, e-shop availability and delivery time, stock per
   Prague store, order code, and URL.

**Done when** each product presented has a `product` read behind it with stock for the
stores the user can reach, and each listing either reached its last page or
says how many pages it left unread.

## Traps

- **Search matches any word, loosely.** `světelný řetěz` returned 300 hits led by brass
  chains sold by the metre and furniture; not one Christmas light chain on the first two
  pages. `aku šroubovák` brought kitchen cabinets and floor trims. Go to the category
  (`/vanocni-osvetleni/`) instead, and check each name against the request.
- **Glued words find nothing.** `akušroubovák` returned 0 with "Měli jste na mysli: Aku
  šroubováky". Split the words or take `did_you_mean`.
- **Product names are in three languages.** In `/vanocni-osvetleni/` the light chains are
  called `LED VÁNOČNÍ ŘETĚZ`, `Lampičky LED`, `VIANOCNI OSVETLENI LED` and `Božićna
  svjetla` (Croatian); `--q řetěz` found 3 of about 30. Read the whole category, or filter
  by parameters (`Napájení`, `Druh ochrany`, `Počet zdrojů světla`) instead of keywords.
- **Two old prices, different meanings.** `regular` ("Naše běžná cena mimo propagační
  období") is set only during a promotion; `prior` ("Predchozí cena", the 30-day low) is
  filled on most cards, discounted or not, and can sit below the price (`Solární lampa
  kulová`: price 69, prior 45). Say "discounted" only when `regular` is present.
- **The listed price can be per m² or per metre.** Vinyl flooring showed 339 Kč / m², but
  it sells by the package: 893,26 Kč for 2.635 m². Brass chain is priced per `bm`
  (running metre). Quote `unit` with every price, and `package_price` when present.
- **JSON-LD availability says InStock for made-to-order goods.** A corner sofa read
  `InStock` in JSON-LD while the page said **zboží na objednávku**, cca 10 pracovních dnů,
  and listed no stores. Trust `availability`.
- **No store list means e-shop only.** Furniture made to order has no "Zkontrolujte
  dostupnost na prodejně" block; `product` prints `stores: null` and no stock lines.
- **Store stock shows as yes/no on the page, as a number in the API.** The page prints
  only **k dispozici** or **nedostupný**; the stock lines carry `qty` (Michle held 3 light
  chains, Letňany 1). Quote the number, and treat 1 as "may be gone by the time you get
  there".
- **Two stores answer as "Karlovy Vary".** Karlovy Vary 2 (Dolní Kamenná 1016/5,
  furniture) has an empty name in the page list and answers with `nazwa: "Karlovy Vary"`;
  tell them apart by address.
- **Categories on a product page are not a path.** The light chain lists 14 categories in
  its breadcrumbs, from `Venkovní vánoční osvětlení` to `Dekorativní osvětlení`. To list
  similar products, take a category from search `categories` or the department menu.
- **No ratings.** Baumax shows no review scores. For a rating, take it from zbozi.cz or
  the maker.
