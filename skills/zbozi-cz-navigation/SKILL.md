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
S=<this skill's base directory>/scripts/zbozi.py
python3 -I $S search raspberry pi 5 [--page 2] [--sort cheapest|priciest]
python3 -I $S category https://www.zbozi.cz/pocitace/elektronicke-stavebnice/ [--q raspberry pi 5] [--page 2] [--sort cheapest|priciest]
python3 -I $S product https://www.zbozi.cz/vyrobek/<slug>/
```
- `search` gives 48 results a page, the total and page count, and the categories the hits
  fall into. It reads the search page's embedded JSON (`__NEXT_DATA__`).
- `category` gives 48 products a page from a category, optionally narrowed by a keyword.
  Category pages embed no data; the script calls the API they load from.
- `product` gives every shop's offer with its **Do obchodu** link.

A page of results is one request instead of a page of clicking, so the five-page sweep
costs seconds. Fall back to the browser (the Chrome tools, see the `claude-in-chrome`
skill, or Playwright) only when the script fails. The browser gets a Seznam consent wall
on first visit: **Souhlasím**, or **Agree** when it renders in English. It sits in a
shadow root that selectors do not reach, so click it by position from a screenshot.

Site mechanics (URLs, pagination, filters, sorting, the JSON fields, the Czech labels) are
in [`references/site.md`](references/site.md).

## The sweep

Thoroughness beats speed here. The cheapest offer is routinely not on page 1, and
bulk packs and unknown brands sit deeper still.

1. **Keyword.** `search` the user's term. Collect every result from pages 1 through 5,
   or all of them if there are fewer. The first output line lists the categories the
   hits fall into; note the ones that fit.
2. **Categories.** `category` each one from step 1, plus any subcategory that fits, and
   collect pages 1 through 5 of each. Category listings carry products the keyword
   search never returns. Run each category bare and once more with `--q`: the bare
   listing finds what the keyword misses, the narrowed one sorts cleanly by price.
3. **Alternate terms.** Two or three variants, swept the same way. The ones that pay:
   diacritics dropped (`sluchatka` for `sluchátka`), a synonym (`notebook`/`laptop`,
   `mobil`/`telefon`), brand plus category instead of a product name (`Apple sluchátka`
   for `AirPods`), generic instead of specific, singular against plural, and a model
   name cut short (`iPhone 15 Pro` for `iPhone 15 Pro Max 256GB`).
4. **Detail pages.** `product` each candidate that could plausibly win. Take the
   lowest offer, the weight or size from `params`, and the **Do obchodu** link belonging
   to that offer. Results of type `offer` are one shop's listing with no comparison page;
   their URL is already the way to the shop.
5. **Rank.** Merge everything found, compute the per-unit price wherever the products
   differ in size (dishwasher powder ranks by price per kg, not per box), rank by the
   user's criterion, and present the top 10 to 20.

Every product presented carries: name, key specs, lowest price, weight or size, and
the direct **Do obchodu** link.

**Done when** every query and every category from steps 1 to 3 has been read to page 5
or exhausted, and every plausible winner has a detail page behind it.

**Ceiling.** Stop at roughly 25 detail pages. Past that, rank the rest on listing
prices and name the candidates left unopened. A sweep that stopped short of the
criterion above, for any reason, says so in the results instead of reading as complete.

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

- **Data comes back `null` now and then** on a search URL that worked a second ago. The
  script retries with backoff; in your own code, treat `null` as "retry", never as "no
  results".
- **The category total is an estimate that grows.** `estimated_total` read 1 106 on
  page 1, 1 972 on page 2, 2 905 on page 3 of the same category. Page until `count`
  comes back 0 or short of 48; never compute the page count from the total. Pages stop at
  99.
- **The `url`s in `search`'s category list carry `?q=<query>`,** so passing one to
  `category` gives the narrowed listing. Strip the `?q=` for the bare one.
- **Prices are in hellers.** `minPrice: 454500` is 4 545 Kč. The script divides; raw JSON
  does not.
- **A Chrome TLS fingerprint gets the consent wall.** `curl_cffi` impersonating Chrome
  receives "Nastavení souhlasu s personalizací" instead of results. Plain `urllib` or
  `curl` with a browser User-Agent gets the data.
