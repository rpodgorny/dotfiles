---
name: zbozi-cz-navigation
description: zbozi.cz product search — sweep keyword results and category listings for the best match, compare offers across shops, rank by price per unit. Use when the user names zbozi.cz, or asks to find, compare or price-check a product on the Czech market.
---

# zbozi.cz

Czech price-comparison site, owned by Seznam.cz. Products live in two independent
places, keyword results and category listings, and neither one contains the other.
Covering both is a **sweep**, and the sweep is the whole skill.

The whole sweep runs **headless**: plain HTTP gets the data, with no browser, no cookies
and no consent wall. [`scripts/zbozi.py`](scripts/zbozi.py) needs only the Python
standard library:
```
python3 -I <this skill's base directory>/scripts/zbozi.py search raspberry pi 5 [--pages 5] [--sort cheapest|priciest]
python3 -I <base>/scripts/zbozi.py category https://www.zbozi.cz/pocitace/elektronicke-stavebnice/ [--q raspberry pi 5] [--pages 5|all] [--sort …]
python3 -I <base>/scripts/zbozi.py product https://www.zbozi.cz/vyrobek/<slug>/
python3 -I <base>/scripts/zbozi.py shop 127401
```
- `search` gives 48 results a page, the total and page count, and the categories the hits
  fall into. A query that is a category name (`umělý vánoční stromek`) is redirected by
  the site to that category; the script follows and prints `redirect_to_category` first.
- `category` gives 48 products a page from a category, optionally narrowed by a keyword.
- `--pages N` reads N pages from `--page` on (`all` = to the end) in one call.
- `product` gives the detail (parameters, category URL, description) and **every** shop's
  offer, cheapest first, with its **Do obchodu** link, delivery and pickup price, `shop_id`.
- `shop` takes a `shop_id` or `/obchod/` URL: rating, the last six months of satisfied
  reviews, pickup places and the shop's firmy.cz record.

Output is JSON lines. Write a long read to a file and filter the file; the script already
handles retries, paging and the nested API shapes, so a hand-written client only
rediscovers them. Pass the script path literally, one command per call: a shell variable
or a loop around it hides what runs from the permission rules of whatever runs you.

Fall back to browser automation only when the script fails. The browser gets a Seznam
consent wall on first visit with no free way to decline: the only free button,
**Souhlasím** / **Agree**, accepts personalised ads for the user, so ask the user before
clicking it. It sits in a closed shadow root that selectors do not reach: click it by its
position from a screenshot.

Site mechanics (URLs, pagination, filters, sorting, the JSON fields, the Czech labels, and
reading the price on a shop's own page after **Do obchodu**) are in
[`references/site.md`](references/site.md).

## The sweep

Thoroughness beats speed here. The cheapest offer is routinely not on page 1, and
bulk packs and unknown brands sit deeper still.

1. **Keyword.** `search` the user's term with `--pages 5`. The first output line lists the
   categories the hits fall into (`categories`, with full URLs); note the ones that fit.
2. **Categories.** `category` each one from step 1, plus any subcategory that fits, and
   collect pages 1 through 5 of each (`--pages 5`). Category listings carry products the keyword
   search never returns. Run each category bare and once more with `--q`: the bare
   listing finds what the keyword misses, the narrowed one sorts cleanly by price.
3. **Alternate terms.** Two or three variants, swept the same way. The ones that pay:
   diacritics dropped (`sluchatka` for `sluchátka`), a synonym (`notebook`/`laptop`,
   `mobil`/`telefon`), brand plus category instead of a product name (`Apple sluchátka`
   for `AirPods`), generic instead of specific, singular against plural, and a model
   name cut short (`iPhone 15 Pro` for `iPhone 15 Pro Max 256GB`).
4. **Detail pages.** `product` each candidate that could plausibly win. Take the
   lowest offer, the weight or size from `params`, and the **Do obchodu** link belonging
   to that offer. Results of type `offer` are one shop's listing with no comparison page:
   their `description` is the shop's own text, and their `url` is a zbozi offer page
   that renders only in a browser.
5. **Shops**, when the user cares who sells it (reputable, a showroom, collection in
   person): `shop` every seller still in the running. `pickup_places` containing
   **Vlastní místa** means the shop has its own pickup points; the `firmy` record has
   their addresses and opening hours. Read `recent_months` alongside the overall rating,
   which can hide a shop that has lately gone bad.
6. **Rank.** Merge everything found, compute the per-unit price wherever the products
   differ in size (dishwasher powder ranks by price per kg, not per box), rank by the
   user's criterion, and present the top 10 to 20.

Every product presented carries: name, key specs, lowest price, weight or size, and
the direct **Do obchodu** link.

**Done when** every query and every category from steps 1 to 3 has been read to page 5
or exhausted, and every plausible winner has a detail page behind it.

**Ceiling.** Stop at roughly 25 detail pages. Past that, rank the rest on listing
prices and name the candidates left unopened. A sweep that stopped short of the
criterion above, for any reason, says so in the results instead of reading as complete.

## Comparing looks

When the choice turns on appearance (shape, colour, how full or natural it looks), judge
from one contact sheet instead of a screenshot per product: screenshots cost the most
context of anything in a shopping run. Rows from `search` and `category` carry `image`;
feed `LABEL=URL` lines to [`scripts/contact_sheet.py`](scripts/contact_sheet.py):
```
uv run <base>/scripts/contact_sheet.py /tmp/sheet1.jpg - < label_url_lines.txt
```
Twelve tiles a sheet at most, labelled with price and a short name, then read the sheet
as an image. Images from another shop (an Alza `image` field) work the same way.

## The price-sorting trap

Sorting a broad term by price (`?razeni=nejlevnejsi`) floats accessories over the
product: cases, bags, cables and adapters are cheaper than the notebook, so they fill
the first pages. Three ways out, in order of how well they work:

- Sweep a narrow subcategory and sort inside that.
- Filter first (manufacturer, specs), then sort.
- Stay on default popularity sorting and read deeper.

It gets worse than accessories: keyword matching is loose, and a cheapest-first sort
brings up loose matches. Page 2 of `raspberry pi 5` sorted cheapest opens with Posca paint
markers. Check every result's name against the query before ranking.

## Headless traps

- **The product page embeds only the top five offers.** Retlux RXL 214 has 21 shops; its
  page carried 5 (2026-12-08), so the cheapest offer can be missing from it. `product`
  reads the API with `limitCheapOffers=-1`, which returns all 21; a hand-written client
  reading `__NEXT_DATA__` misses the rest.
- **A query with no hit in a category answers status 404,** not an empty list
  (`pocitace/` for `světelný řetěz 300 LED`). The script treats it as zero rows; any other
  non-200 status stops it.
- **Data comes back `null` now and then** on a search URL that worked a second ago. The
  script retries with backoff; in your own code, treat `null` as "retry", never as "no
  results".
- **The `url`s in `search`'s category list carry `?q=<query>`,** so passing one to
  `category` gives the narrowed listing. Strip the `?q=` for the bare one.
- **Offer pages (`/nabidka/<id>/`) embed no data,** with or without their `?d=` token:
  the page fetches everything client-side. Use the offer's `description` from `search`,
  or open the page in a browser.
- **The category total is an estimate that grows.** `estimated_total` read 1 106 on
  page 1, 1 972 on page 2, 2 905 on page 3 of the same category. Page until `count`
  comes back 0 or short of 48; never compute the page count from the total. Pages stop at
  99.
- **A short category slug is not always a path.** `vanocni-svetelne-retezy/` works on its
  own, `vanocni-dekorace/` answers `Bad category` and needs its full path. Take category
  URLs from `search`'s `categories` or `product`'s `category`.
- **Prices are in hellers.** `minPrice: 454500` is 4 545 Kč. The script divides; raw JSON
  does not.
- **A Chrome TLS fingerprint gets the consent wall.** `curl_cffi` impersonating Chrome
  receives "Nastavení souhlasu s personalizací" instead of results. Plain `urllib` or
  `curl` with a browser User-Agent gets the data.
