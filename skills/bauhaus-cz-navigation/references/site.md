# bauhaus.cz site mechanics

Observed on the live site, verified 2026-12-08. Re-check anything that stops behaving and
update this file when it moves.

## Access

- The shop is a Vue Storefront app (Magento behind it) on Cloudflare. Plain HTTP
  (`urllib` with a browser User-Agent) gets pages, the catalog API, store stock, ratings
  and the Prefixbox search API. No challenge, no cookies needed.
- Headless playwright-cli loaded every page normally too (no HeadlessChrome block).
- Cookie dialog "Jaké cookies používáme": decline with the link **všechny zamítnout.**
  ("Můžete je taky všechny zamítnout."); the buttons are **Nastavení preferencí** and
  **Povolit vše**.
- The site's own search page `/serp?q=` is client-rendered: its HTML carries no results,
  which come from the Prefixbox API below (checked 2026-12-08). The catalog XHRs put
  `from=…&size=…&sort=…` in the URL; the POST body takes the same and is what the script
  sends.

## URLs

| What | URL |
|---|---|
| Search page | `/serp?q=<query>`; sort adds `&pf-sort-direction=price%20asc`, filters `&pf-filters=(((brand%20eq%20'Makita')))` |
| Category | `/<slug>-<pimcore id>` (e.g. `/aku-sroubovaky-a-aku-vrtacky-245008`, `/svetelne-retezy-243963`) |
| Category, filtered / sorted | `?manufacturer=7010`, `?kategorie_produktu=14833`, `&sort=final_price` (browser only: `&` and `sort=` are disallowed) |
| Product | `/<slug>-<artikl number>` (e.g. `/bosch-professional-aku-sroubovak-go-3-32083554`); the trailing number is the SKU |
| Brand | `/produkty?brand_page=true&manufacturer=<id>` |
| Store | `/odborna-centra/<link>` (e.g. `/odborna-centra/cestlice`); list at `/odborna-centra/` |
| Image | `/img/600/744/resize/catalog/product<image>` (`image` field of the product) |

- A search for a category name does **not** redirect: `světelné řetězy` and `makita`
  stayed on `/serp`.
- Search loads 52 a page ("Zobrazit další výsledky" button); categories load 50 a page by
  infinite scroll. Neither has page numbers in the URL.

## Search: Prefixbox

`GET https://api.prefixbox.com/search/results/` with header
`ocp-apim-subscription-key: <key>` and query
`btr=<box tracker>&pattern=<query>&top=<≤100>&page=<n>&orderby=<…>&filter=<OData>&useMerchandising=true`.

- Key and tracker come from `https://integration.prefixbox.com/<website id>` (gzip JS;
  website id = `__INITIAL_STATE__.config.prefixbox.website`, `0df5d477-…`). First line:
  `var apiKeys = {"prefixbox-ai-search-key":"…"}`; the tracker is
  `SearchEngineConfiguration.BoxTracker`. Seen: key `44721dcb…`, tracker `9f1e51c1-…`.
- `orderby`: empty (relevance), `price asc`, `price desc`, `updatedAt desc` ("Od nejnovějšího").
- `filter`: OData, e.g. `(((brand eq 'Makita') or (brand eq 'Dewalt')))`,
  `(((price ge 500) and (price le 1500)))`. Prices are with VAT here.
- Response: `count`, `documents[].document` with `displayText` (name),
  `alternativeDisplayText` (short spec), `sku`, `priceValue`, `minPrice` (the
  struck-through earlier price, only on discounted items), `brand` (absent on unbranded
  items), `displayAvailability` (`Dostupné online` / `Nedostupné online`),
  `availableStoreCount` (`Skladem v 6 prodejnách`, `V odborných centrech nedostupné`),
  `category` (`A|B|C` path), `url`, `imageUrl`, `ean`. `filters[]` are facets: `category`
  (paths), `brand`, `price` range, `displayAvailability`, `availableStoreCount`, `material`.
- Only in-stock products come back (`availability` facet is all `in stock`).

## Catalog API (Vue Storefront → Elasticsearch)

`POST /api/catalog/vue_storefront_catalog/<index>/_search`, body is an Elasticsearch query;
`from`, `size`, `sort`, `_source`, `aggs`, `track_total_hits` work in the body.
Indexes: `product`, `category`, `attribute`, `cms_block`, `cms_page`.

The site's category listing query:
```json
{"query":{"bool":{"filter":{"bool":{"must":[
  {"terms":{"visibility":[2,3,4]}},{"terms":{"status":[0,1]}},
  {"terms":{"stock.is_in_stock":[true]}},{"terms":{"category_ids":[676]}}]}}}}}
```
Brand and facet filters add `{"terms":{"manufacturer":[7010]}}`; sort is
`final_price` asc/desc or `updated_at` desc; default has no sort. Price ranges go on
`final_price`, which is **without VAT** (÷ 1.21).

### Product fields

| Field | Holds |
|---|---|
| `sku` | artikl number ("Artiklové číslo"), also the URL suffix |
| `name`, `produktklammerung` | name, short spec shown after it in the H1 (`hrubý; 30 kg`) |
| `price`, `final_price`, `special_price` | without VAT |
| `price_incl_tax`, `final_price_incl_tax` | with VAT, **computed by the proxy from `price` + `tax_class_id`**: request those in `_source` or they come back `null` |
| `regular_price` | with VAT; equal to the current price on every item checked, including discounted ones |
| `history_min_price` | `{min_price, percentage_discount, obsolescence_period}`: the struck-through price and the "Ušetříte N%" figure. Present only on discounted items (4 124 of the active catalogue) |
| `tier_prices[]` | `{qty, value}`: "95,- / ks od 42 kusů balení" |
| `prepocetceny`, `prepoctenacena`, `prepoctenemnozstvi`, `jednotkaprepoctu` | unit price: flag, price, per amount, unit option id (7217 Kilogram, 7234 Litr, 7230 Ctverecni metr, 7219 Metr …) |
| `stock.qty`, `stock.is_in_stock` | e-shop stock: `qty > 0` shows **Dostupné online**, 0 shows **Nedostupné online** |
| `ospres` | 8280 Click and Collectable, 8209 Yes, 8598 Never |
| `zaruka` | BAUHAUS extended warranty option id (7238 = `5 let`) |
| `labels[]` | `sell_off` Doprodej, `free_shipping` Doprava zdarma, `only_online` Pouze online, `warranty` BAUHAUS záruka, `qty_discount`, `new` Novinka, `sale` Z aktuálního letáku |
| `position_in_store_array` | `{<store code>: [{department, shelf, field, main_warehouse_location}]}`: the page's "Umístění produktu na prodejně: Regál: 11, Místo: 1" |
| `manufacturer` | brand option id; `0` = no brand |
| `category_ids`, `category_tree` | category ids, breadcrumb names |
| `usp1`…`usp5`, `dodani`, `ean`, `description` | bullet points, box contents ("Co najdete v balení?"), EAN, HTML description |
| `atributy_<n>_<name>` | parameters, option ids (e.g. `atributy_219_napeti`) |

### Category and attribute docs

- `category`: look up by `url_path` (the URL path without the slash) or `id`. Holds `id`,
  `name`, `product_count` (includes out of stock; the page count is in-stock only: 328 vs
  134 for aku šroubováky), `filterable_attributes` (the facet codes the page shows),
  `available_sort_by`, `children_data`.
- `attribute`: by `attribute_code`; `frontend_label` and `options[] {value, label}` turn
  option ids into text. `manufacturer` has 959 options.

## Store stock and other endpoints

| Endpoint | Returns |
|---|---|
| `GET /api/ext/vaimo-storelocator/stocks-api/indice/vue_storefront_catalog/sku/<sku>` | `result[] {product_sku, code, qty, status}` per store; `status "0"` = not in stock |
| `POST …/stocks-api/indice/vue_storefront_catalog/stocksBySkus` body `{"store":"","skus":[…]}` | the same for many SKUs (stores with nothing may be missing) |
| `GET /api/ext/vaimo-reviews/reviews/getRatings/product_ids/<sku>,<sku>…` | Bazaarvoice ratings per SKU, `collection_source` `all`/`verified`/…, `average_rating`, `count`; **max 50 ids** a call, more returns `BAD_REQUEST` inside a 200 |
| `GET /api/ext/vaimo-reviews/reviews/getReviews/product_id/<sku>/limit/4/cursor/false/ratings/false` | review texts |

Quantities are exact and can be fractional (`18.5` for wallpaper sold by the metre). The
store pop-up shows the same numbers: "(Skladem 5)", "Není skladem na prodejně", headed
"Poslední aktualizace skladu dnes 7:00": stock is refreshed once a day.

## Stores

`__INITIAL_STATE__.stores.stores` on any page (or `bauhaus.py stores`): `name`,
`warehouse_identifier` (the stock `code`), `store_identifier`, `link`, address,
`opening_hours[]`, `special_hours[]`, `latitude`/`longitude`.

| Code | Store | From Praha-Háje (straight line) |
|---|---|---|
| 884 | Čestlice (U Makra 130, D1 exit 6 Průhonice) | 4.6 km |
| 883 | Praha 4, Pankrác (Budějovická 409/1a) | 6.3 km |
| 882 | Praha 8, Dolní Chabry (Ústecká 822) | 12.7 km |
| 391 | Trmice, Ústí nad Labem | |
| 889 | Plzeň | |
| 886 | Liberec | |
| 887 | České Budějovice | |
| 888 | Brno Ivanovice | |
| 885 | Brno (Heršpická) | |

In the browser, **Vyberte prodejnu** in the header picks a store; the product page then
shows "Skladem Čestlice (18)" and the shelf.

## In-page state

- `window.__INITIAL_STATE__` in the SSR HTML (about 1.2 MB, includes all attribute
  options and the store list): `product.current` is the same document the catalog API
  returns. No JSON-LD on product pages.
- In a browser, `document.querySelector('#app').__vue__.$store.state` is the live store:
  `product.current`, `stores.selectedStore`.

## Product page wording

| Block | Text |
|---|---|
| Badges above the name | `BAUHAUS záruka`, `Doprava zdarma`, `Doprodej`, `Pouze online`, `Novinka`, `Z aktuálního letáku` |
| Price | `Ušetříte 23%`, `1 959,-` (struck), `1 500,-`; tiers `99,- / ks`, `95,- / ks od 42 kusů balení`; unit in listings `(1 Litr = 137,-)` |
| Doručení domů (home delivery) | `Skladem` + **Přidat do košíku**, or `Nedostupné online` with the button disabled |
| Rezervovat a vyzvednout na prodejně (Click and Collectable items) | `Skladem v 6 prodejnách`, or with a store chosen `Skladem Čestlice (5)`; **Rezervovat na prodejně** |
| Ověřit dostupnost (seen on `ospres` Yes items, both at 0 in the chosen store) | `Momentálně není skladem na Čestlice (0)`; **Ověřit dostupnost na prodejně** |
| Location | `Umístění produktu na prodejně: Regál: 126`, `Místo: 1`; **Ukázat mapu prodejny** |
| Rating | `Hodnocení 4.6 z 5 hvězdiček`, `(7)` |
| Code | `Artiklové číslo 32083554` |

No delivery date or shipping price appears on the product page; those come up only in
the cart and checkout, behind a cart session.

## Czech terms

| Czech | English |
|-------|---------|
| Hledejte produkt, kategorii nebo značku | Search box |
| všechny zamítnout / Povolit vše | Decline all / Allow all (cookies) |
| Seřadit: Dle relevance / Od nejnovějšího / Od nejlevnějšího / Od nejdražšího | Sort: relevance / newest / cheapest / most expensive |
| Zobrazit další výsledky | Load more results |
| Dostupné online / Nedostupné online | Can / cannot be ordered for delivery |
| Skladem v N prodejnách | In stock in N stores |
| V odborných centrech nedostupné | Not in any store |
| Není skladem na prodejně / Momentálně není skladem | Not in stock at the store |
| Odborné centrum / prodejna | Store |
| Vyberte prodejnu / Zvolte si své odborné centrum | Choose your store |
| Rezervovat na prodejně | Reserve for pickup |
| Regál / Místo | Shelf (aisle rack) / position |
| Ušetříte N% | You save N % |
| Doprodej | Sell-off (line being discontinued) |
| Pouze online | Online only |
| Z aktuálního letáku | From the current leaflet (promotion) |
| Artiklové číslo | Article number (SKU) |
| Co najdete v balení? | What is in the box |
| Prodloužená záruka BAUHAUS | BAUHAUS extended warranty |
