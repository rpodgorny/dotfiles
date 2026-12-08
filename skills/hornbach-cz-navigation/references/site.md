# hornbach.cz site mechanics

Observed on the live site, verified 2026-12-08. Re-check anything that stops behaving and
update this file when it moves.

## Access

- Python `urllib` with a browser User-Agent and `Accept` / `Accept-Language` headers gets
  search, category, product and store pages in full, and answers POSTs to the GraphQL
  endpoint `/frontend/query` (below).
- **`curl` gets a "Client Challenge" page** (a JavaScript bot check, assets under
  `/_fs-ch-…/`) for every URL, robots.txt too, with the same User-Agent, over HTTP/2 or
  HTTP/1.1. The script detects the page's `<title>Client Challenge</title>` and stops; if
  urllib starts getting it too, switch to the browser path, which loads normally
  (playwright-cli headless, no `--headed` needed).
- The site's own GraphQL API: `POST /frontend/query?fitlocale=cs-CZ&operationName=<op>`
  with JSON `{"operationName", "variables", "query"}`, `Content-Type: application/json`,
  `Origin`/`Referer` of the site; `hbMarketCookie` picks the store as for pages. No other
  cookie or token needed (verified 2026-12-08). The script uses two operations:
  - `marketModal`, variables `{"input": {"abstractProductId": "12087510"}}`:
    `storeAndProduct.product.offerList[]` of `merchantId` (`CZ<storeId>`),
    `availabilityText` (`22 ks okamžitě k dispozici`), `supplementaryText`,
    `supplementaryTextState`; all ten stores in one answer. `store.nearbyStoreList[]` adds
    names and distances from the selected store.
  - `searchListing(searchTerm, filter)` / `categoryListing(categoryId, filter)` with
    `filter.excludeInactiveFilters: false`: `filterList[].valueList[]` filled with every
    value and its `articleCount`. The arguments to repeat are in the page's Apollo cache
    key (`categoryListing({"categoryId":"S12791","filter":{…}})`).
- Cookie dialog on first browser visit, **"Chráníme vaše soukromí"**: **Použít jen nutné
  cookies** (necessary only = decline), **Povolit všechny cookies** (accept all),
  **Provést jiný výběr** (customise). A separate in-page box on product pages asks to
  load BazaarVoice reviews (**Přijmout**); leave it, the rating is in the page data.

## URLs

| What | URL |
|---|---|
| Search | `/s/<term>` (path, URL-encoded; `?q=` gives a 404) |
| Category | `/c/<slug path>/S<id>/`, e.g. `/c/stroje-naradi-a-dilna/naradi/vrtacky-kladiva-aku-sroubovaky/aku-vrtacky-od-18v/S24430/` |
| Department hubs | `/c/stroje-naradi-a-dilna/S11542/`, `/c/osvetleni-a-elektro/S11541/`, `/c/vanocni-stromky-a-vanocni-dekorace/S12127/`, `/c/zahrada/S11537/` … (all on the home page) |
| Product | `/p/<slug>/<id>/`; `id` is the order number (`abstractProductId`, = JSON-LD `sku`) |
| Brand | `/s/<Brand>` (the product's `brand.brandUrl`) |
| Store page | `/moje-prodejna/prodejna-hornbach-<town>/`; all stores: `/moje-prodejna/prodejny-hornbach/` |
| Image | `https://media.hornbach.cz/hb/packshot/as.<n>.jpg?dvid=8` (`dvid=7` thumbnail) |

Listing parameters (search and category alike):

| Param | Meaning |
|---|---|
| `page=N` | page N, **72 rows a page**; `pageSize=36` is honoured, `pageSize=144` gave 72 |
| `sort=` | `SCORE` (Relevance, default), `PRICE_ASC`, `PRICE_DESC`, `RATING_DESC`, `BRAND_ASC`, `BRAND_DESC`, `TITLE_ASC`, `TITLE_DESC` |
| `f.<filterId>=<value>` | facet value; repeat the key to OR values (`f.ec_brand=Konstsmide&f.ec_brand=Lafiora`) |
| `r.price=<min>_<max>` | price range in Kč (`0_500`, `189.00_500.00`) |
| `isInitialRequest=false` | added by the browser and by search redirects; harmless |

- A search term that matches a category **redirects** to it:
  `/s/akušroubovák` → `/c/…/aku-sroubovaky-do-12v/S12792/?searchTerm=akušroubovák&isInitialRequest=false`.
  A term matching a service page redirects there: `/s/akce` →
  `/sluzby/trvale-nizke-ceny/` (no listing at all).
- Search ignores diacritics (`svetelny retez` = `světelný řetěz`, 217 each).
- Zero hits: `/s/akuskrutkovac` answers 200 with `articleCount: 0`.

## Page data

Every page is server-rendered with an Apollo cache as JSON in a `<script>`:

| Page | Variable | Root keys |
|---|---|---|
| Search / category | `window.__APOLLO_STATE__` | `ROOT_QUERY["searchListing({…})"]` or `ROOT_QUERY["categoryListing({…})"]`, `ROOT_QUERY.store` → `Store:<id>` |
| Product | `window.__ARTICLE_DETAIL_APOLLO_STATE__` | `Product:product:<id>:<id>_ST`, `Store:<id>`, `Breadcrumb:S<id>` |

Read with `json.JSONDecoder().raw_decode(html, end_of_"= ")`. Values like
`{"__ref": "Store:669"}` point to another top-level key. Product pages also carry one
JSON-LD `Product` block (`sku`, `gtin13`, `brand`, two `offers`: ParcelService and
OnSitePickup at the selected store with `availableAtOrFrom.branchCode`).

### Listing payload

`articleCount` (total), `pageCount`, `pageNumber`, `pageSize`, `category`
(`productCategoryId`, `name`, `url`, `siblingList`, `relativesList`; absent on search),
`indexedSearchesLinkList` (related searches), `filterList`, `itemList`.

`itemList` holds `Product` objects plus `{"__ref": "ListingCmsItem:…"}` tiles (guides,
"doprava zdarma"); skip those. Product fields:

| Field | Holds |
|---|---|
| `title`, `url`, `abstractProductId` | name, URL, order number |
| `brand.name` | brand |
| `defaultPrice` | `price`, `unit` (`ks`, `m²`, `Balení`, `m`), `prefix` (`od` = cheapest of several variants) |
| `originalPrice` | earlier price when discounted (null on all ~500 rows checked, five listings) |
| `basicPrice` | per-unit price: `{price: 119.8, unit: "m"}` for a 5 m garland at 599 Kč |
| `volumePriceList[]` | quantity price: `minimumAmount` + `minimumUnit` → `defaultPrice.price` (a tree 1 090 Kč, 999 Kč from 5 ks) |
| `rating` | `averageRating`, `reviewCount` (BazaarVoice) |
| `offerDV.availabilityStatusText` | online: `Koupit on-line` / `V současné době nelze koupit on-line` |
| `offerRA.availabilityStatusText` | store: `Rezervovat v prodejně` / `Nelze rezervovat`; **no stock count** |
| `offerDV.merchant` | `name`, `isMarketplaceMerchant` (marketplace sellers: `TK Gruppe CZ`, `Beliani CZ`, `Smartydum CZ` …) |
| `ribbonList[].label` | `NOVINKA`, `Top produkt` |
| `mainImage.url` | image |

Subcategories of a category are **not** in the state; they are the HTML links one level
below the category's path (`<a href="/c/…/vrtacky-kladiva-aku-sroubovaky/aku-vrtacky-od-18v/S24430/">`).

### Filters

`filterList[]`: `filterId`, `title`, `filterType` (`MULTI_VALUE`, `CATEGORY_VALUE`,
`RANGE_VALUE`), `valueList[]` (`title`, `value`, `articleCount`, `isChecked`).
**In the page's embedded state `valueList` is empty** except for values already checked in
the URL, and the price range (4 entries: overall min, chosen min, chosen max, overall
max). The page loads the values with the listing query and `excludeInactiveFilters: false`
when the filter dialog opens; `filters` sends that query itself.

| Param | Title | Values seen |
|---|---|---|
| `f.dsall` | Dostupnost | `dostupné v prodejně` (in the selected store), `lze rezervovat`, `zobrazit pouze dostupné`, `lze objednat on-line`, `lze objednat pouze on-line` |
| `r.price` | Cena | `<min>_<max>` |
| `f.ec_brand` (search) / `f.brand` (category) | Značka | `Konstsmide`, `Lafiora`, `DeWalt`, `Bosch Professional` … |
| `f.seller` | Prodejce (seen on search) | `HORNBACH`, marketplace names |
| `f.hb_product_ts` (search) / `f.fnew` (category) | Nově v sortimentu | `Nové výrobky` |
| `f.co_att_*` (search), `f.fix*` (category) | product attributes | `f.co_att_lichtfarbe=Teplá bílá`, `f.co_att_stromversorgung=Baterie`, `f.fixakkuspannung` (battery voltage) |

The URL value is the checkbox label without its count: "Konstsmide(46)" → `Konstsmide`.

## Product data

`Product:` object in `__ARTICLE_DETAIL_APOLLO_STATE__`:

| Field | Holds |
|---|---|
| `defaultPrice`, `originalPrice`, `basicPrice`, `volumePriceList` | as on listings |
| `offerDV` | online: `canBeAddedToCart`, `canBeAddedToCartText` (`Koupit on-line` / `V současné době nelze koupit on-line`), `deliveryTimeText` (`Dodací lhůta cca 1-2 pracovních dní`), `merchant` |
| `offerRA` | the **selected store**: `availabilityText` (`97 ks okamžitě k dispozici`), `supplementaryText` + `supplementaryTextState` (`Vyzvednutí zdarma`/SUCCESS, `V současné době není k dispozici`/ERROR), `canBeAddedToCartText` (`Rezervovat v prodejně` / `Nelze rezervovat`), `deliveryTimeText` (`připraveno k vyzvednutí za 2 hodiny`), `articleLocation.areaAisle` (`Nářadí, Vnitřní`, `Zahrada, Vnější`), `marketDelivery` (delivery from the store, from 1 228 Kč) |
| `rating` | `averageRating`, `reviewCount` |
| `primaryAttributeList`, `attributeList` | `{key, value}` specs; primary holds e.g. `Záruka na stroje od spol. HORNBACH: 5 let` |
| `eanList`, `brand`, `breadcrumbList`, `variantGroupList`, `datasheetList` | EAN, brand (+ `brandUrl`), category path, variants, PDFs |

A marketplace product has `offerRA` null: no store stock, delivery 2–4 working days.

## Stores and stock

The selected store is the cookie **`hbMarketCookie=<storeId>`** (the browser also sets
`hbMarketSession`). Without it the site uses **669 Praha Velká Chuchle**. The cookie
drives the product page's `offerRA`, the listing's `offerRA` reserve status and the
`dostupné v prodejně` filter (148 hits at Čestlice, 145 at Velká Chuchle for
`světelný řetěz`). An unknown id falls back to 669 without an error.

| Id | Store | Address |
|---|---|---|
| 668 | HORNBACH Čestlice / Praha | Lipová 281, 251 01 Čestlice (nearest to Háje, just past the city edge) |
| 660 | HORNBACH Praha - Černý Most | Chlumecká 2398, 198 00 Praha 9 |
| 669 | HORNBACH Praha Velká Chuchle | Strakonická 62, 159 00 Praha 5 |
| 663 | HORNBACH Praha - Řepy | Slánská 2, 163 00 Praha 6 |
| 664 | Hradec Králové | Rovná 1697 |
| 666 | Plzeň | U Prazdroje 2750/24 |
| 661 | Brno | Heršpická 3 |
| 665 | Olomouc | Rolsberská 664/10 |
| 662 | Ostrava | Bílovecká 3, Svinov |
| 667 | Ostrava-Vítkovice | Rudná 2978/11 |

Opening hours seen at 669: Po–Pá 06:30–21:00, So 07:00–21:00, Ne 08:00–21:00, with
special hours listed per date (10. 12. 2026: 6:30–20:00).

In the browser, **Zkontrolovat dostupnost v nejbližší prodejně** on a product page opens
`section[data-testid="market-modal"]` ("Vybraná prodejna", then "Nejbližší prodejny"):
every store with its stock line, from one `/frontend/` call (`operationName=marketModal`,
`storeAndProduct.product.offerList[].availabilityText` per `merchantId` `CZ<storeId>`).
The class names are hashed (`header_v2_…`); select by `data-testid`, `address` and the
`/moje-prodejna/prodejna-…` links. **Vzdálenost** is measured from the selected store, not
from the user.

## Czech terms

| Czech | English |
|-------|---------|
| Zadejte hledaný výraz / Najít | Search term / Search |
| Použít jen nutné cookies / Povolit všechny cookies | Necessary cookies only (decline) / Allow all |
| Seřazeno podle: Relevance / Cena vzestupně / Cena sestupně / Hodnocení | Sorted by: relevance / price up / price down / rating |
| Všechny filtry / Filtrovat podle / Zobrazit výsledky (N) | All filters / Filter by / Show N results |
| Dostupnost: dostupné v prodejně / lze rezervovat / lze objednat on-line | Availability: in the store / reservable / orderable online |
| Koupit on-line | Buy online (delivery) |
| V současné době nelze koupit on-line | Currently not buyable online |
| Rezervovat v prodejně / Nelze rezervovat | Reserve in store / Cannot be reserved |
| 97 ks okamžitě k dispozici | 97 pcs available right now (in the selected store) |
| V současné době není k dispozici | Currently not available (in that store) |
| Vyzvednutí zdarma / připraveno k vyzvednutí za 2 hodiny | Free pickup / ready for pickup in 2 hours |
| Dodací lhůta cca 1-2 pracovních dní | Delivery in about 1–2 working days |
| Doručení z prodejny | Delivery from the store (by truck, priced by distance) |
| Zkontrolovat dostupnost v nejbližší prodejně | Check availability in nearby stores |
| Nastavit jako moji prodejnu | Set as my store |
| Vzdálenost | Distance (from the selected store) |
| Prodejce | Seller (HORNBACH or marketplace) |
| od 100 Kč | from 100 Kč (cheapest variant) |
| Trvale nízké ceny | Permanently low prices (Hornbach's pricing policy) |
| NOVINKA / Top produkt | New / Top product (ribbons) |
| Záruka na stroje od spol. HORNBACH: 5 let | Hornbach's 5-year machine warranty |
| Toto zboží zatím nikdo nehodnotil | No reviews yet |
