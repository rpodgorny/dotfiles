# alza.cz site mechanics

Observed on the live site, verified 2026-11-29. Re-check anything that stops behaving and
update this file when it moves.

## Access

- Cloudflare in front of everything (`server: cloudflare`, `cf-mitigated: challenge` on a
  blocked request). A browser-grade TLS fingerprint gets through: `curl_cffi` with
  `impersonate="chrome"` or `"safari"` passed every time, `"firefox"` only sometimes.
- Other hosts (`m.alza.cz`, `webapi.alza.cz`) are challenged the same way.

## URLs

| What | URL |
|---|---|
| Search | `https://www.alza.cz/search.htm?exps=<query>` |
| Search, page N | `https://www.alza.cz/search-pN.htm?exps=<query>` |
| Category | `https://www.alza.cz/<slug>/<id>.htm` (e.g. `/mechanicke-klavesnice/18860751.htm`) |
| Category, page N | `https://www.alza.cz/<slug>/<id>-pN.htm` |
| Product | `https://www.alza.cz/<slug>-d<numeric id>.htm` |

A search term matching a category name redirects to the category with
`?evt=re&exps=<query>` appended. That is the reliable way to learn a category id
(`robotický vysavač` → `/roboticke-vysavace/18850167.htm`). A wrong id does not 404: it
redirects to some other category.

## Sorting

Sort links are `a.js-sort-item` with `data-sort` and, in categories, `data-seourl`. The SEO
URLs are real pages and page like any category (`-p2.htm`):

| Label | data-sort | Category URL |
|---|---|---|
| Doporučujeme | 0 | default |
| Nejprodávanější | 7 | `/nejprodavanejsi-nejlepsi-<slug>/<id>.htm` |
| Nejlevnější | 1 | `/levne-<slug>/<id>.htm` |
| Nejdražší | 2 | `/luxusni-nejdrazsi-<slug>/<id>.htm` |
| Dle hodnocení | 6 | `/<slug>-recenze/<id>.htm` |
| Nejnovější | 5 | `#sort_5` only (JavaScript) |

On search pages every sort link is a `#sort_N` fragment: JavaScript only, so a headless
client cannot sort a search.

## Listing markup

24 items per page.

| Selector | Holds |
|---|---|
| `#lblNumberItem` | total item count (followed by "položek") |
| `.browsingitem` | one product card; `data-code` = order code, `data-id` = numeric id |
| `a.name` | product name and URL (strip the `?o=N` position suffix) |
| `.js-price-box__primary-price__value` | current price, `1 379,-` |
| `.ads-pb__original-price` | struck-through previous price, when discounted |
| `.avlVal` | availability text: `Skladem`, `Skladem > 5 ks`, `Skladem > 10 ks u dodavatele`, `Na cestě`, `Očekáváme …`, `Momentálně nedostupné`, `Rozbaleno/Zánovní/Použité - skladem 1 ks` |

Prices and counts in the text use a no-break space (U+00A0) or a narrow no-break space
(U+202F) as the thousands separator (`8 339,-`). Normalise both before a regex.

## Product page

- JSON-LD `@type: Product`: `name`, `sku` (order code), `mpn`, `gtin13`, `brand.name`,
  `aggregateRating` (`ratingValue`, `ratingCount`), and `offers` with `availability`
  (`InStock`, `Discontinued`, …) and `priceSpecification` entries typed `RegularPrice` and
  `SalePrice`.
- **`offers.availability` is unreliable:** `InStock` on a "Momentálně nedostupné" page.
- The visible stock line is `span.stcStock.avlVal` (one per page, inside `.stcInfo`); its
  class `avl0` … `avl4` grades it: `avl0` Skladem, `avl2` Rozbaleno, `avl3` Zánovní or
  Použité, `avl4` Momentálně nedostupné (only these seen).
- Unavailable products show a **Hlídat dostupnost** button instead of **Do košíku**.
- Warranty: a text node "Záruka N měsíců" in `.moreInfo .item`.
- An analytics push in the raw HTML (`{…"event":"view_item_detail"}`) carries one item
  object: `item_price` (without VAT), `item_price_vat`, `item_alza_stock` (false = ships
  from the supplier, matching "u dodavatele"), `item_brand`, `item_breadcrumb`.
  `item_dropship` is true on in-stock items too, so it says nothing about stock.
- Returned-stock variants are separate products: `-levne-` (Rozbaleno), `-sleva-` (Zánovní,
  order code `…_newish`, "Zboží nese drobné známky používání"), `-bazar-` (Použité, order
  code `…_closeout`).
- A second JSON-LD block is the `BreadcrumbList`, which is the category path.
- After a burst of requests the page comes back without the JSON-LD blocks (throttled).
  Slow down to about 1.5 s per request.
- The visible page also carries "Kód:" (order code), delivery promises ("Do půlnoci
  objednáš, ráno v AlzaBoxu máš"), and the upsell box "Doporučujeme přidat k nákupu".

## Delivery estimate

Verified 2026-12-03. The delivery date is filled in by JavaScript: a `fetch()` of the
page does not contain it, so read it from a rendered tab.

- Under the stock button, **Zjistit přesný termín doručení** opens a postcode (PSČ) form.
- Once a postcode is entered, Alza keeps it for the browser session, and every product
  page shows `<day> <date> u Vás (PSČ <psč>, <town>)` under the stock button. Tabs opened
  before it was set need a reload.
- Read it from the page text: `document.body.innerText.match(/.{0,40}u Vás \(PSČ[^)]*\)/)`.

## Czech terms

| Czech | English |
|-------|---------|
| Hledat | Search |
| Odmítnout vše / Rozumím | Decline all / I agree (cookies) |
| Doporučujeme | Recommended (default sort) |
| Nejlevnější / Nejdražší | Cheapest / Most expensive |
| Nejprodávanější | Best-selling |
| Dle hodnocení | By rating |
| Skladem | In stock |
| Rozbaleno | Opened (open-box) |
| Zánovní | Nearly new (returned, light signs of use) |
| Použité / Bazar | Used |
| Momentálně nedostupné | Currently unavailable |
| Hlídat dostupnost | Watch availability (shown instead of the cart button) |
| Na cestě / Očekáváme | On the way / Expected |
| u dodavatele | at the supplier (longer delivery) |
| Záruka N měsíců | N-month warranty |
| Do košíku | Add to cart |
| položek | items |
| Kód | Order code |
| Zjistit přesný termín doručení | Find the exact delivery date |
| u Vás | at your place (delivery) |
