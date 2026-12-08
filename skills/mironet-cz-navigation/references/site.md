# mironet.cz site mechanics

Observed on the live site, verified 2026-12-08. Re-check anything that stops behaving and
update this file when it moves.

## Access

- Plain HTTP (`urllib`, `curl` with a browser User-Agent) gets home, search and category
  pages in full. No Cloudflare, no cookies needed.
- **Product pages (`+dp<id>/`) redirect plain HTTP** with a 302 to
  `/altcha/verify?ctx=…`, a "Ověřte, že nejste robot" page (an ALTCHA proof-of-work
  check). A real browser (playwright-cli, headless included) got the product page with no
  check. This skill reads products only in a browser and does not script past the check.
  A search whose term is an exact order code redirects to the product page, so it lands
  on the check too.
- **Stock is not in the HTML** but its service answers plain HTTP (below).
- robots.txt is ignored by the user's choice; `sort=`, `/order/` and the price history
  are used like any other URL.
- Cookie bar on first browser visit: **Odmítnout vše** (decline all), **Rozumím** (agree).

## URLs

| What | URL |
|---|---|
| Search | `/ProductList/showSearch?EXPF=<query>` |
| Page N (any listing) | add `PgID=<N>` |
| Department (top level) | `/<slug>+rzn<id>/` (e.g. `/pocitace-a-notebooky+rzn10761/`), a hub of subcategories |
| Category | `/<path>+c<id>/` (e.g. `/audiovideo/sluchatka+c25098/`) |
| Category, filterable | `/<path>+fc<id>/?…`: same listing, the form that honours `EXPT`, `pn…[]`, `fPF`, `fPT` |
| Brand | `/<brand>+v<id>/` (e.g. `/raspberry+v28641/`) |
| Product | `/<slug>+dp<id>/`; the slug is cosmetic, a stale one redirects to the current |
| Image | `/Foto/s3/<code>.webp` (listing), `/Foto/s4/<code>.webp` (larger) |

- 24 products per page. Page N beyond the end returns no `#productContainer` items.
- A search for a category name does **not** redirect to the category: `sluchátka` gives a
  search listing whose count equals the category's. Search is diacritics-insensitive
  (`sluchatka` = `sluchátka`).
- The search page lists the categories its hits fall into, in two tabs:
  `#incategories` ("Produkty v kategoriích": `+fc<id>/?EXPT=<query>` links) and
  `#categories` ("Kategorie": plain category links plus preset filtered views such as
  `…+fc14401/?pn11473[]=Interní&pn11038[]=SSD&ab=19849`).

## Filters and sorting

Facets are checkboxes in `.PFBox form`. Each block has `data-param="pn<id>[]"`, a title in
`.PFIVsubtitle` (or `.PFIVleftsubtitle`), and `label.PFIVitem` options whose `input` value
is what the form sends, with counts in `.PFIVIpocet`. Repeat a parameter to OR values.

| Param | Facet | Values seen |
|---|---|---|
| `pn10658[]` | Stav zboží (condition / offer) | ` Jen nové` (leading space!), `Akční nabídky`, `Black Friday`, `Rozbaleno`, `Bazar`, `Repasovaný`, `Top produkt` |
| `pn6227[]` | Skladem (in stock where) | `Skladem`, `Praha`, `Praha-Nupaky`, `Praha 4-Chodov`, `Praha 8-Invalidovna`, `Brno`, … |
| `pn4293[]` | Značka (brand) | `SONY`, `SAMSUNG`, … as printed |
| `fPF`, `fPT` | Cena od / do (price, Kč) | integers |
| `EXPT` | Hledání textu v kategorii (keyword inside the category) | text |
| other `pn…[]` | category-specific (colour, type, interface) | see `filters` |

Category-specific facet ids differ per category; read them with `mironet.py filters`.
Range sliders other than price (frequency, impedance) are JavaScript-only.

Filters and `EXPT` apply only on the `+fc<id>/` URL form; on `+c<id>/` they are ignored
without an error (the count stays the category total). In the browser, the page applies
them through `/Ajax/axfilter`.

Sort tabs (`#sort-tabs li[data-sort]`): 0 Top (default), 1 Nejlevnější, 2 Nejdražší,
3 A-Z, 6 Nejnovější, 5 Dle slevy. They set `sort=<n>`, which works on plain HTTP on
search, `+c<id>/` and `+fc<id>/` alike, combines with filters, and holds across `PgID`.

## Listing markup

| Selector | Holds |
|---|---|
| `#ItemCount` | "1312 produktů": the count after filters |
| `#productContainer div.item_b` | one product card; `id="item_b_<id>"`, `data-code` = order code |
| `a.item_b_name` (`h2` inside) | name and URL |
| `.item_b_cena` | current price, `10&nbsp;615&nbsp;Kč` |
| `.item_s_cena .trought` / `.percent` | struck-through earlier price / `-6%`, when discounted |
| `.item_b_popis` | one-line spec summary (often absent) |
| `.ikonyAkceBox` | badges: `Black Friday`, `Rozbaleno`, `Bazar`, `Garance vrácení`, … |
| `.skladovost` | stock, filled by JavaScript (see below) |

Each card repeats its markup for desktop and mobile layouts (`.item-large-screen`,
`.item-mobile`); select inside one of them or deduplicate. "Nejžádanější produkty" is a
best-seller strip outside `#productContainer`.

## Stock service

Every card and product page has an empty
`div.skladovost.skladovost_<id>[rel="<code>|<id>|<price w/o VAT>|item|<id+1>"]`. The page
POSTs the rels of all cards at once, form-encoded, to
`https://sklad.mironet.cz/jtd_axstoreShort.php` with `x=<rel>##<rel>…&lg=1`. The answer
is JSON: `html` is JavaScript, one
`jQuery('.skladovost_<id>.skladovost_item').html("<escaped HTML>")` per product carrying
the stock lines below, and `json` is `{<id>: {soldout: 0|1, code}}`. No cookie or
Referer needed.

Per store (the "Kdy zboží dostanu?" pop-up behind a stock line):

- `GET /order/storedetail?id=<code>&type=info`: HTML with `div.prodejna` per store,
  name in `.nazev_cena b`, an empty `div.pobockasklad_<store id>` slot (Praha 4 Chodov
  is `23`, Praha 8 Invalidovna `31`, Nupaky `4`).
- `GET https://sklad.mironet.cz/jtd_axstoreFillAll.php?item[<code>]=1`: JSON whose
  `html` is JavaScript filling those slots,
  `jQuery('.pobockasklad_23').html('<span class="dodani1">1 ks - ihned</span>')`;
  `dodani1` marks on the shelf now, otherwise a day (`zítra`, `pozítří`, `11. 12.`).
  Ids it fills that the pop-up does not name (`1`, `1010`, …) are skipped.

## Price history

The **Transparentní historie ceny** button on the product page opens
`/Productdetail/HistoryPrice/<dp id>` (a frame with buttons) and loads
`GET /Productdetail/axHistoryPrice/<dp id>/<0 = 30 days | 1 = 180 days>`: JSON
`{"20261108": {"date": "8. 11. 2026", "price": 3490}, …}`, one entry per day the price
changed. It answers **400** unless the request carries `X-Requested-With: XMLHttpRequest`
and a `Referer` that is a product URL (`…+dp<id>/`), as the page's own request does.
`<dp id>` is the number in the product URL.

## Stock lines

The rendered `.skladovost` holds up to three lines:

| Class | Holds | Examples |
|---|---|---|
| `.sklad1` | headline: where and when | `Doručíme - 10. 12.`, `Ihned na 2 prodejnách nebo u Vás doma - zítra`, on product pages the stores by name: `Skladem - centrála Praha 4 (metro Chodov), Nupaky (Praha východ), Plzeň, Kladno nebo u Vás doma - 8. 12.` |
| `.sklad6` | quantity and source | `Skladem 5+ kusů`, `Skladem 1 kus`, `Skladem u dodavatele 4 kusy` |
| `.sklad4` | short form of sklad1 | `Skladem`, `Doručíme - 10. 12.` |

`Není skladem – na dotaz` (not in stock, on request) appears in listings. A sold-out
product page has **no** stock block of its own and no JSON-LD `availability`; it shows a
**Produkt je vyprodaný - na dotaz** button instead of a stock line. The other
`.skladovost` blocks on that page belong to carousel products.

## Product page

- JSON-LD `Product`: `name`, `sku` (order code), `mpn`, `brand.name`, `image`, and
  `offers.price` = **the price paid** (the sale price when discounted), `availability`
  (absent when sold out). A second block is the `BreadcrumbList`.
- `.product_nakupni_udaje .pnu-content`: `.product_sale` (`-6%`), `.product_oldprice`
  (earlier price), `.product_dph` (price with VAT), `.product_bezdph` (without VAT),
  `.product_sale_info` ("původní cena je nejnižší cena 30 dní před začátkem akce …": the
  earlier price is the 30-day low before the promotion, as Czech law requires).
- `.product_info`: `Kód:`, `Výrobce:`, `Záruka: 24 měsíců`, `P/N:`.
- `#PDLeft .ikonyAkceBox`: `Stav zboží: Nové` / `Rozbaleno` / …, promotion badges.
- No star ratings or review counts were found; the tab **Poradna (N)** is a Q&A forum.
- "Všechny varianty produktu (N)" links to the product's other variants.

## Returned stock

Separate products with their own code (seen `905…`), price and stock. The name starts with
the condition, the slug ends with it:

| Name starts | Slug ends | Facet value |
|---|---|---|
| `Rozbaleno - …` (opened, unused) | `-rozbaleno+dp<id>/` | `Rozbaleno` |
| `Bazar - …` (used) | `-bazar+dp<id>/` | `Bazar` |
| (not seen) | | `Repasovaný` (refurbished) |

The one Rozbaleno item checked carried the full 24-month warranty.

## Czech terms

| Czech | English |
|-------|---------|
| Hledaný výraz / Hledat | Search term / Search |
| Odmítnout vše / Rozumím | Decline all / I agree (cookies) |
| Top / Nejlevnější / Nejdražší / Nejnovější / Dle slevy | Default / Cheapest / Most expensive / Newest / By discount |
| Ihned na N prodejnách | On the shelf now in N stores |
| Kdy zboží dostanu? | When will I get it? (store pop-up) |
| Transparentní historie ceny | Price history |
| Skladem | In stock |
| u dodavatele | at the supplier (longer delivery) |
| Doručíme - 10. 12. | We deliver on 10 Dec |
| na N prodejnách nebo u Vás doma | in N stores, or delivered to you |
| centrála Praha 4 (metro Chodov) | head office store, Prague 4 |
| Není skladem – na dotaz / Produkt je vyprodaný | Not in stock, on request / Sold out |
| Stav zboží: Nové / Rozbaleno / Bazar / Repasovaný | Condition: new / opened / used / refurbished |
| Jen nové | New only |
| Akční nabídky | Promotions |
| bez DPH | without VAT |
| Záruka N měsíců | N-month warranty |
| Hlídat cenu / Nastavit hlídání | Watch price / Set a watch |
| Vložit do košíku | Add to cart |
| Poradna | Q&A forum |
| Garance doručení do Vánoc | Delivery-by-Christmas guarantee |
