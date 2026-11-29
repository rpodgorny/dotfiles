# zbozi.cz site mechanics

Layout and labels as observed on the live site. Verified 2026-02-01 (headless section 2026-11-29); re-check any
selector or parameter that stops behaving, and update this file when it moves.

## Cookie consent

Seznam.cz branded dialog on first visit. **Souhlasím** grants free access with
personalised ads; the paid ad-free options are the alternative.

## Search

- Search bar at the top, placeholder "Zboží je boží", element `search "Vyhledat"`.
- Autocomplete suggestions appear while typing.
- Enter, or the red search button, executes.

## Pagination

- Page indicator reads **"X / Y"**, current over total.
- **"Další výsledky"** goes to the next page.
- URL parameter: `?strana=2`, `?strana=3`, and so on. Read the total first.

## Category navigation

- Homepage shows main categories with icons and dropdown arrows; **"Zobrazit další"**
  expands the full set, **"Zobrazit méně"** collapses it.
- Subcategories sit at the top of a category page, again behind "Zobrazit další".
- Categories nest up to 5 levels.
- Breadcrumbs at the top (`< Elektronika`) walk back up.
- URLs mirror the hierarchy: `/elektronika/tv-a-audio-video/audio/sluchatka/`.
- `/kategorie/` lists the whole tree, in expandable sections (˄/˅).

## Filtering

- **"Filtr"** opens the panel; **"Zobrazit produkty"** applies;
  **"Smazat všechny filtry"** clears.
- Common filters: Cena, Pouze skladem, Výrobce. Others vary by category.
- Manufacturer list is searchable through the "Hledat značku" field.
- URL parameters: `?vyrobce=X`, `?dostupnost=pouze-skladem`.

## Sorting

Sort button (arrows icon) sits next to Filtr.

| Option | Meaning | Parameter |
|---|---|---|
| Podle oblíbenosti | by popularity (default) | (none) |
| Od nejlevnějšího | cheapest first | `?razeni=nejlevnejsi` |
| Od nejdražšího | most expensive first | `?razeni=nejdrazsi` |

Price sorting on a broad term surfaces accessories ahead of products. The workarounds
are in `SKILL.md`.

## Product detail page

- Reached by clicking the product name or image in a listing.
- **"Doporučené nabídky"** compares offers across shops.
- **"Všechny parametry"** expands the full specification table, which is where weight
  and volume live.
- **"Do obchodu"** leaves for the shop's own product page.
- **"Hlídat"** watches the price, **"Porovnat"** adds to a comparison.
- Variants (storage size and similar) are clickable buttons on the same page.

## Czech terms

| Czech | English |
|-------|---------|
| Vyhledat | Search |
| Zobrazit další | Show more |
| Zobrazit méně | Show less |
| Filtr / Filtrování | Filter / Filtering |
| Cena | Price |
| Pouze skladem | In stock only |
| Výrobce | Manufacturer |
| Porovnat ceny | Compare prices |
| Do obchodu | Go to shop |
| Skladem | In stock |
| Nejlevnější | Cheapest |
| Další výsledky | Next results |
| Všechny parametry | All parameters |
| Hlídat | Watch (price) |
| Souhlasím | I agree |
| Hmotnost | Weight |
| Strana | Page |

## Headless access

Verified 2026-11-29. Plain HTTP with a browser User-Agent works; no cookies needed.

| Page | URL | Embedded data |
|---|---|---|
| Search | `/hledani/?q=<query>&strana=N&razeni=nejlevnejsi` (redirects to `/hledej/`) | `__NEXT_DATA__` → `props.pageProps.data` |
| Product | `/vyrobek/<slug>/` | `__NEXT_DATA__` → `props.pageProps.data` |
| Category | `/<path>/` | `data: null`; use the category API below |

Search data (`props.pageProps.data`):

- `totalResults`, `resultsPerPage` (48), `paging.currentPage`, `paging.totalPages`.
- `results.results[]`, mixed:
  - `type: "product"`: compared across shops. `minPrice`, `maxPrice`, `shopCount`,
    `availability`, `rating` (percent), `ratingCount`, `parameters` (short spec strings),
    `url` = `/vyrobek/<slug>/`.
  - `type: "offer"`: a single shop's listing. `price`, `priceBeforeDiscount`, no comparison
    page.
- `categoryMenu.items[]`: `displayName` and `url` of the categories the hits fall into.
  The `url` carries `?q=`, and as a category page it is client-rendered too.
- `filters.sorting.values[]`: `name` and `href` for each sort.

Product data:

- `minPrice`, `medianPrice`, `maxPrice`, `offers.shopCount`, `offers.offersCount`.
- `offers.items[]`: `shop.name`, `shop.ratings` (percent), `price`, `minPriceDelivery`,
  `availability` (`in_stock`, `week_or_more`, …) and `url`, a `/clickthru?...` redirect
  that is the **Do obchodu** link.
- `parameterGroups[].parameters[]`: `name`, `values[].displayValue`, `unit`. Weight and
  volume live here.

All prices are integers in **hellers** (CZK × 100).

## Category API

Category pages load their listing from an API that also answers plain HTTP, with no
cookies. Verified 2026-11-29.

```
https://www.zbozi.cz/api/v2/category-search?categoryPath=<path>%2F&page=N
    [&q=<keyword>] [&criterion=price&direction=asc|desc]
```

- `categoryPath` is the category URL path with a trailing slash, URL-encoded
  (`pocitace%2Felektronicke-stavebnice%2F`). An unknown path returns
  `{"status": 400, "statusMessage": "Bad category"}` with HTTP 200, so check `status`.
- `page` is 1-based, 48 documents a page, capped at 99. Past the end, `documents` is
  empty.
- Sort: `criterion=price&direction=asc` is the page's `?razeni=nejlevnejsi`,
  `direction=desc` is `nejdrazsi`. No criterion = popularity. `sort=`, `razeni=` and
  `offset=` are rejected with status 400.
- `paging.totalDocuments` / `totalPages` are estimates that grow as you page deeper
  (1 106 → 1 972 → 2 905 on pages 1–3). Page until `documents` comes back empty or short.
- `documents[]` hold either `product` (`displayName`, `url` = `/vyrobek/<slug>/`,
  `minPrice`, `medianPrice`, `maxPrice`, `shopCount`, `availability`, `rating`,
  `vendorName`, `parameters[]` of `displayName`/`displayValue`) or `offer`
  (`displayName`, `url` = `/nabidka/<id>/`, `price`, `priceBeforeDiscount`,
  `shop.displayName`, `availability`, `delivery.minPrice`). Prices in hellers.
- `category.displayName`, and the facet aggregates `aggVendors`, `aggParameters`,
  `aggPriceRanges`, `aggAvailabilities` for building filters.

To rediscover it if it moves: open the category page in a browser, sort or page it, and
filter the network log for `category-search`.
