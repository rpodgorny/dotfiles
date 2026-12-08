# zbozi.cz site mechanics

Layout and labels as observed on the live site. Verified 2026-02-01 (headless sections 2026-12-08); re-check any
selector or parameter that stops behaving, and update this file when it moves.

## Cookie consent

Seznam.cz branded dialog on first visit (in English: **Agree**, **Subscribe**, **Free for
14 days**). **Souhlasím** grants free access with personalised ads; the paid ad-free
options are the alternative. There is no free decline, so clicking it consents for the
user: ask first. Headless API reads never meet the dialog.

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

Verified 2026-12-08. Plain HTTP with a browser User-Agent works; no cookies needed.

| Page | URL | Data |
|---|---|---|
| Search | `/hledani/?q=<query>&strana=N&razeni=nejlevnejsi` (redirects to `/hledej/`) | `__NEXT_DATA__` → `props.pageProps.data` |
| Product | `/vyrobek/<slug>/` | the product API below (`__NEXT_DATA__` carries only 5 offers) |
| Category | `/<path>/` | `data: null`; use the category API below |
| Shop profile | `/obchod/<slug>/<id>/` (`/obchod/<id>/` redirects there) | `__NEXT_DATA__` → `props.pageProps.data.transformedResponse` |
| Offer | `/nabidka/<offerId>/?d=<token>` | none, with or without `?d=`: client-rendered |

All prices are integers in **hellers** (CZK × 100); `-1` marks a missing price
(`priceBeforeDiscount`, `pickup.min2ndPrice`).

## Search page

A search whose query is a category name comes back as `data.redirectTo` (a category
path) plus `searchQuery`, with no `results`; the browser lands on the bare category.

Search data (`props.pageProps.data`):

- `totalResults`, `resultsPerPage` (48), `paging.currentPage`, `paging.totalPages`.
- `results.results[]`, mixed:
  - `type: "product"`: compared across shops. `minPrice`, `maxPrice`, `shopCount`,
    `availability`, `rating` (percent), `ratingCount`, `parameters` (short spec strings),
    `brandName`, `description`, `url` = `/vyrobek/<slug>/`.
  - `type: "offer"`: a single shop's listing. `price`, `priceBeforeDiscount`,
    `description` (the shop's text), `parameters`, `shop` (`id`, `name`,
    `ratings.main.rating`/`count`), `image`, and `detailUrl` = `/nabidka/<offerId>/?d=…`.
    Its `url` is an opaque click-tracking token, not a path.
- `categoryMenu.items[]`: `displayName` and `url` of the categories the hits fall into.
  The `url` carries `?q=`.

There is no search API: `/api/v2/category-search` without a `categoryPath` answers
`Bad category`. With a top-level `categoryPath` (from `/api/v2/category-list`) and `q` it
searches that whole subtree, a slower stand-in (16 requests a page) if the search page
stops answering.

## Product API

```
GET /api/v3/product/<slug>/?filterFields=<fields>&limitCheapOffers=-1
```

Verified 2026-12-08. Without `filterFields` the answer is only `id` and release date; name
the fields wanted. The script asks for `displayName, minPrice, medianPrice, maxPrice,
shopCount, rating, parameters, description, productNo, vendor, category, cheapestOffers`.

- `product.cheapestOffers.count` and `.offers[]`: every offer with `limitCheapOffers=-1`
  (21 of 21 for Retlux RXL 214, where the page embeds 5). Not sorted: sort by `price`.
  Each offer: `displayName`, `price`, `availability` (`in_stock`, `week_or_more`, …),
  `description` (the shop's text), `shop` (`id`, `displayName`, `rating` percent or `-1`,
  `recensionCount`), `delivery.minPrice`, `pickup.minPrice`, `parameters[]`, and `click`,
  the `/clickthru?c=…` **Do obchodu** link.
- `product.parameters[]`: `displayName`, `displayValue`, `displayAbbreviation` (unit).
  Weight and volume live here.
- `product.category`: `displayName`, `canonicalPath` (sometimes only the last slug),
  `paths[]` (the full path, top level first).
- `product.rating` (percent), `productNo`, `vendor.displayName`, `description`.

Found in the page's JS bundles (`/v3/product/` calls with `filterFields:"cheapestOffers",
limitCheapOffers:-1`). To rediscover it if it moves, search the lazily loaded chunks named
in `/_next/static/chunks/webpack-*.js` for `/v3/product/`.

Shop profile data (`transformedResponse`):

- `name`, `id`, `registrationDate` (Unix time).
- `ratings.main` (`rating` percent, `count`); `ratings.communication`, `deliveryDate`,
  `deliveryQuality`; `ratings.monthlyRating.monthRatings[]` of `satisfiedCount` /
  `totalCount` per month, oldest first.
- `pickupPlaces[]`: **Vlastní místa** means the shop's own pickup points (a store or
  showroom); `depotsCount` counts them. The rest are carrier networks (Zásilkovna, PPL
  ParcelShop, Balíkovna…).
- `deliveryMethods[]`, `paymentMethods[]`.
- `urlFirmy` (the firmy.cz company record: address, hours) and `urlFirmyPobocky` (its
  pickup locations).
- `reviews[]` (`positiveComment`, `negativeComment`), paged 20 at a time.

A shop with no zbozi rating shows `ratings: 0` inside product offers.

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
  A known category with no hit for `q` returns `status: 404` with empty `documents`.
- Product documents carry `votes` (the rating count) beside `rating` (percent), and
  `categoryId`.
- `page` is 1-based, 48 documents a page, capped at 99. Past the end, `documents` is
  empty.
- Sort: `criterion=price&direction=asc` is the page's `?razeni=nejlevnejsi`,
  `direction=desc` is `nejdrazsi`. No criterion = popularity. `sort=`, `razeni=` and
  `offset=` are rejected with status 400.
- `paging.totalDocuments` / `totalPages` are estimates that grow as you page deeper
  (1 106 → 1 972 → 2 905 on pages 1–3). Page until `documents` comes back empty or short.
- `product.parameters[]` entries carry any subset of `displayName`, `displayValue`,
  `displayAbbreviation` (unit): `{"displayValue": "smrk"}`, `{"displayName": "s osvětlením"}`.
- `documents[]` hold either `product` (`displayName`, `url` = `/vyrobek/<slug>/`,
  `minPrice`, `medianPrice`, `maxPrice`, `shopCount`, `availability`, `rating`,
  `vendorName`, `parameters[]` of `displayName`/`displayValue`) or `offer`
  (`displayName`, `url` = `/nabidka/<id>/`, `price`, `priceBeforeDiscount`,
  `shop.displayName`, `availability`, `delivery.minPrice`). Prices in hellers.
- `category.displayName`, and the facet aggregates `aggVendors`, `aggParameters`,
  `aggPriceRanges`, `aggAvailabilities` for building filters.

To rediscover it if it moves: open the category page in a browser, sort or page it, and
filter the network log for `category-search`.

## Shop pages behind Do obchodu

Verified 2026-12-03. The first "Kč" amount in a shop page's text is often not the product
price: free-shipping thresholds ("Doprava zdarma od 5 000 Kč"), upsells and instalment
offers sit above it. Read the price from structured data, in this order:

1. JSON-LD `@type: Product` → `offers.price` (a `SalePrice` in `priceSpecification` wins).
2. Microdata `meta[itemprop=price]` (`content="3975.00"`).
3. The platform's price element. Shoptet shops (many small Czech shops; `shoptet` appears
   in the page source) use `.price-final`; they carry microdata but no Product JSON-LD.
