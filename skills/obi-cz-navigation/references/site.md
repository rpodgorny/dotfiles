# obi.cz site mechanics

Observed on the live site, verified 2026-12-08. Re-check anything that stops behaving and
update this file when it moves.

## Access

- Plain HTTP (`urllib` with a browser User-Agent) gets everything: search and category
  pages, product pages, and the JSON APIs below. No Cloudflare, no bot check, no cookies
  needed. The listing pages are a Vue app (server-rendered tiles, 72 a page), but the
  JSON API they call is the cleaner source.
- Endpoints used: `/find/suchen/` (listings), `/article-service/` (stock per store),
  `/api/disc/store/locator/` (stores), and the `/search/`, `/c/`, `/p/` pages. Pages also
  call `/decom/api-public/webinterface` (the e-commerce backend): it answers plain HTTP
  with the visitor's session only (`anonymous`, `cartTotalItemsCount`, `cartTotalSum`,
  customer name and address fields), nothing about products (checked 2026-12-08).
- Cookie banner ("Používáme soubory cookies") on first browser visit: **Odmítnutí**
  (decline), **OK** (accept), **Otevřít nastavení** (settings).
- The selected store lives in the cookie `obi_storeid=<NNN>` (the site also sets
  `geomarket`). Sending that cookie is how the script picks a store; nothing else changes.

## Page URLs (what a person opens)

| What | URL |
|---|---|
| Search | `/search/<query>/` (query percent-encoded, spaces as `%20`) |
| Category | `/<parent-slug>/<slug>/c/<id>`; `/c/<id>` alone 301-redirects to it |
| Product | `/<category-slug>/<slug>/p/<code>`; `/p/<code>` alone 301-redirects to it |
| Store | `/prodejna/<slug>` (e.g. `/prodejna/praha-roztyly`) |
| Image | `https://bilder.obi.cz/<uuid>/<profile>/image.jpeg`; profiles `pr07D` 112 px … `pr07F` 300 px, `pr07H` 600 px, `pr07I` 700 px; product page uses `prZZA`/`prZZH` |

Query parameters on search and category pages (the app's router; `obi.py list` accepts
a category URL carrying them and translates):

| Page param | Meaning | API param |
|---|---|---|
| `page=N` | page | `pageNumber=N` |
| `sortprice=asc\|desc` | price ascending / descending | `preisSortierung=asc\|desc` |
| `sortrating=desc` | rating | `bewertungSortierung=desc` |
| `minprice`, `maxprice` | price range, Kč | `minpreis`, `maxpreis` |
| `_brand=A,B` | brands, ORed | `marken=A,B` |
| `basecolor=white,black` | colour keys | `grundfarben=…` |
| `_availability=online,store` | orderable online / in stock at the selected store | same |
| `rating=4` | at least N stars | same |
| `categoryId=<id>` | restrict a search to a category | `kategorieId=<id>` |
| `_textFilter<id>--<name>=v1~~~v2` | text facet, values ORed with `~~~` | same |
| `_numberFilter<id>--<name>~<unit>=min~max` | numeric facet, either side may be empty | same |

Sort labels in the UI ("Všechny filtry" → **Řazení**): Nejoblíbenější (default),
Hodnocení, Cena vzestupně, Cena sestupně.

## Listing API

`GET /find/suchen/suche/artikel?query=<q>&<params>`: search.
`GET /find/suchen/kategorie/<id>?<params>`: category. Same response shape.

- A query with no hits answers **HTTP 404 with the normal JSON body**
  (`gesamtanzahlErgebnisse: 0`). A query that is a product code answers 200 with
  `redirect.redirectUrl` (the product page) and no rows. No category redirect was seen:
  `grily`, `vánoční stromky`, `sekačky na trávu` all stay searches.
- `gesamtanzahlErgebnisse` total, `seitenAnzahl` pages. 72 rows a page, but the first
  page sometimes carries more (82 for `dlažba`, `barva`) with no overlap with page 2.
- `filter.sortierbareFilter[]`, by `filterAuspraegung`:
  `kategorieFilter` (`kategorien` tree with `anzahl`; on a category page also
  `aktiveKategorie` = this category's subtree with `urlPfad`), `markenFilter.marken[].name`,
  `farbFilter.grundfarben[].key`, `preisFilter.minPreis/maxPreis`,
  `verfuegbarkeitenFilter` (`onlineBestellbar.anzahl`, `imMarktVorraetig.anzahl`,
  `.marktName` once a store is chosen), `kundenBewertungenFilter`, and
  `finelineFilter` (`filterId`, `filterName`, `filterTyp` `text` with `filterWerte[].name`
  or `numerisch` with `filterMin/filterMax/filterMasseinheit`). `obi.py filters` prints
  the ready `--filter` keys.
- Each row of `ergebnisListe[]`:

| Field | Holds |
|---|---|
| `artikelNummer` | order code ("Číslo výrobku") |
| `artikelName`, `markenName`, `kategorieName` | name, brand, leaf category |
| `jsonLdPreis` | price of one sale unit (piece or pack), `"502.56"` |
| `preise.preisPrimary` | the big price on the tile; `einheit: "m²"` for goods sold by area |
| `preise.preisSecondary` | per-unit price (`einheit` `kg`, `l`, `ks`, `m`), or for area goods the pack price (`einheit: "{verkaufseinheit}"`) |
| `preise.vergleichsPreisPrimary/Secondary` | struck-through earlier price, when discounted |
| `preise.ersparnis.formattedValue` | `- 22 %` |
| `preise.promotionReleasePeriod` | `01.10.2026 ‒ 31.12.2026` |
| `anzeigeOnlineBestellbarkeit` | `BESTELLBAR`, `NICHT_BESTELLBAR`, `LIEFERUNG_ABHAENGIG_VON_PLZ`, `LIEFERUNG_AN_PLZ`, `LIEFERUNG_NICHT_AN_PLZ`, `KEIN_ONLINE_MARKT` |
| `anzeigeMarktVerfuegbarkeit` | `KEIN_MARKT_AUSGEWAEHLT` (no store chosen), `RESERVIERBAR`, `VORRAETIG`, `NICHT_VORRAETIG` |
| `markt.marktNummer`, `markt.anzeigeText` | the chosen store (`000` = none) |
| `durchschnittBewertungen`, `anzahlBewertungen` | rating, review count |
| `bilder[].urlSchema` | image URL with `[PROFIL]` to replace |
| `detailseitenUrl` | product path |
| `isSponsoredProductAd` | sponsored row |

Price parts come as strings: `vorKommaStellen` `"1 099"` (NBSP thousands),
`nachKommaStellen` `"-"` or `"94"`.

## Store stock API

`GET /article-service/store-availabilities/cz/<code>` →
`[{"storenumber": "046", "stock": 51, "channelkup": true, "channelbrowsable": true, "channelshiptostore": false}, …]`

- Exact piece counts per store. `000` is the e-shop warehouse (equals the product page's
  hidden `ecmAvailability`).
- **Only stores holding stock are listed**; a missing store means 0.
- `channelkup` = reserve & collect possible there.

## Store list API

`GET /api/disc/store/locator/country/cz` → `{"stores": [...]}`, 33 entries;
`/api/disc/store/locator/country/cz/store/<NNN>` gives one. Fields: `storeNumber`, `name`,
`street`, `zip`, `city`, `lat`, `lon`, `hours` (`"Po - Pá: 07:00 - 20:00 hod.\nSo - Ne: …"`),
`phone`, `url`, `hasReserveAndCollect`, `services[]`. Store `001` "Praha-Sterboholy OBK"
has `lat: 0` and no stock entries: not a shop, skip it.

Prague stores, distance from Praha-Háje (metro Háje, 50.0308, 14.5276):

| No. | Store | Address | km |
|---|---|---|---|
| 046 | Praha - Roztyly | Tomíčkova 9, 148 00 Praha 4 | 3.6 |
| 014 | Praha - Štěrboholy | Nákupní 390/4, 102 00 Praha 10 | 4.9 |
| 002 | Praha - Modřany | Lhotecká 446, 140 00 Praha 4 | 7.2 |
| 004 | Praha - Prosek | Prosecká 78, 190 00 Praha 9 | 10.1 |
| 003 | Praha - Ruzyně | Výtvarná 3, 161 00 Praha 6 | 16.5 |

Hours seen: Roztyly and Modřany Po–Pá 7–20, So–Ne 8–20; Štěrboholy Po–Pá 7:30–20.

## Product page

Server-rendered (no JSON-LD, no embedded state), about 38 kB. Send `obi_storeid` to get
the store lines.

| Selector | Holds |
|---|---|
| `h1[data-ui-name="ads.overview-description.product-name.h1"]` | name |
| `input[name=code]` | order code; `.article-number` reads "Číslo výrobku 7078827" |
| `input[name=ecmAvailability]` | e-shop stock, pieces |
| `.buybox .strike-price-omnibus-switch` | two copies of the price block, `_present` (with strike price) and `_absent`; the shown one has no `display:none` |
| `.price-switch-label__hd` / `__rua` | price for home delivery / reserve in store (identical in all cases seen); absent when neither channel is open, then the price is the bare `[data-ui-name="ads.price.strong"]` |
| `.saving`, `del` | "Ušetříte 22%", struck price (per m² for area goods) |
| `div.font-xs` with "Prodejní jednotka" | pack price for area goods: `502,56 Kč* / Prodejní jednotka` |
| `input[name=channel][value=hd]` → `label .radio-text` | delivery line; `disabled` when impossible |
| `input[name=channel][value=rua]` → `label .radio-text` | pickup line |
| `.overview__available .overview__wrapper` | chosen store's stock line |
| `.ratingbar span.star-4-8` | rating 4.8 (`star-0` = none) |
| `a[href="#BVRRContainer"]` | "Hodnocení (9)": review count (reviews themselves load from Bazaarvoice) |
| `ul.overview__detail-list li` | highlight bullets |
| `table.c-datalist` | parameters (`th` name, `td` value; numbers carry no unit) |
| `a.normal[wt_name^="breadcrumb.level"]` | category path |

Buybox wording:

| Text | Meaning |
|---|---|
| Online cena | online price (label over the price) |
| Dodání domů (Balík, Dodací lhůta 2-3 pracovní dny) | home delivery, parcel, 2–3 working days |
| Dodání domů (Přepravní společnost, …) | delivery by freight carrier (bulky goods) |
| Dodání domů v současné době není možné | no home delivery |
| Rezervuj & vyzvedni v prodejně (Připraveno k vyzvednutí do 2 hod) | reserve & collect, ready within 2 h |
| Vyzvednutí v marketu v současné době není možné | no pickup at the chosen store |
| V prodejně OBI Praha - Roztyly 51 výrobků skladem | 51 in stock at that store |
| … méně než 3 výrobků skladem | fewer than 3 (the API gives the exact count) |
| Na dotaz na prodejně - není skladem | not in stock there, ask the store |
| Ověřit dostupnost v jiných prodejnách | check other stores (opens the stock-per-store panel) |
| Vybraná prodejna | chosen store |
| Cena vč. DPH 21%, plus náklady na doručení | price incl. VAT, plus delivery |

Delivery cost table on the page: Balík 49–349 Kč, Spediční služba (freight) 799–1999 Kč;
pickup in store free.

## Listing tile wording

| Text | Field value |
|---|---|
| Online k dispozici | `BESTELLBAR` |
| Online není k dispozici | `NICHT_BESTELLBAR` |
| Vyzvednout: Vyberte prodejnu | no store chosen |
| K rezervaci v Praha - Roztyly | `RESERVIERBAR` |
| Není skladem v Praha - Roztyly | `NICHT_VORRAETIG` |

## Czech terms

| Czech | English |
|-------|---------|
| Hledat | Search |
| Všechny filtry / Řazení | All filters / Sort |
| Značka / Cena / Barva / Hodnocení / Dostupnost | Brand / Price / Colour / Rating / Availability |
| Číslo výrobku | Order code |
| Prodejna / Vybrat prodejnu | Store / Choose a store |
| skladem / není skladem | in stock / not in stock |
| Rezervuj & vyzvedni | Reserve & collect |
| Prodejní jednotka | Sale unit (pack) |
| Ušetříte | You save |
| Vlastnosti výrobku | Product properties |
| Rozměry a hmotnost (netto) | Dimensions and weight |
| Do nákupního košíku | Add to cart |
