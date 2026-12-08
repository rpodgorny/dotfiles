# baumax.cz site mechanics

Observed on the live site, verified 2026-12-08. Re-check anything that stops behaving and
update this file when it moves.

## Who runs it

**BM ČESKO s.r.o.** (IČ 04335813, Türkova 1272/7, 149 00 Praha 4 – Chodov), part of the
Polish **Merkury Market** group (the footer links ebaumax.at, ebaumax.de and merkury.hr;
the app is `topsa.merkurymarket.ekarta.cz`), not the defunct Austrian bauMax AG. The platform is Merkury's own CMS: Polish names show through in URLs, classes
and API fields (`vrobek` = výrobek, `szukaj` = search, `koszyk` = cart, `dostepnosc` =
availability, `zapas` = stock, `sklep` = store). A full e-shop: about 23 stores, delivery,
free pickup in every store ("Osobní odběr … 0 Kč"), "Klikni a vyzvedni" (click and collect,
about 24 h), per-store stock check on product pages.

## Access

- Plain HTTP (`urllib` with a browser User-Agent) gets home, search, category and product
  pages in full. Cloudflare sits in front but served no challenge; no cookies needed.
- Headless browser (playwright-cli, HeadlessChrome UA) loaded everything; `--headed` was not
  needed.
- Cookie dialog "Vyberte si cookies, které použijeme": **Odmítnout všechny** (decline all),
  Nastavení COOKIES, Povolit všechny.

## URLs

| What | URL |
|---|---|
| Search | `/vyhledvn/szukaj.html?szukaj=<query>` |
| Search, page N | `/vyhledvn/<N>,,strona.html?szukaj=<query>` |
| Search inside one category | `/vyhledvn/<catid>-<slug>,szukaj.html?szukaj=<query>`; page N: `/vyhledvn/<N>,<catid>-<slug>,strona.html?szukaj=…` |
| Department hub | `/technika/`, `/zahrada-a-stavebniny/`, `/vybaveni-interieru/`, `/nabytek/`, `/vybaveni-a-dekorace-bytu-a-domu/` |
| Category | `/<slug>/` (one level, e.g. `/aku-vrtacky/`, `/vanocni-osvetleni/`) |
| Category, page N | `/<slug>/page,<N>,filtry.html` |
| Category, filtered | `/<slug>/[page,<N>,]<values>,filtry.html?<params>` (below) |
| Brand across a category | `/e-shop/vyrobci/<brand>,<id>,<category>,filtry.html` (linked from product pages) |
| Product | `/vrobek/<slug>,<id>.html`; `<id>` is the web id, not the order code |
| Store page | `/praha-10---michle/`, `/praha-5---stodulky/`, `/praha-9---letnany/`, `/brno/` … |
| Image | `/gfx/baumax/_thumbs/sklep_oferta/<id>/<name>_v1,<hash>-jpg.webp` |

- Search pages hold **24** products, category pages **36**.
- Search reports `Bylo nalezeno <b>N</b> vhodných položek` and a pager `‹ z 19 ›`;
  category pages show no total, only the pager (`.ax-pager a.last`).
- Search lists the categories its hits fall into (`.type-filter_wyszukiwarka a`,
  "Nářadí (209)"), each a `/vyhledvn/<catid>-<slug>,szukaj.html` link.
- A search with no hits says **Nebyly nalezeny žádné výsledky** and may offer **Měli jste
  na mysli:** with a corrected query link.
- A search never redirects to a category; `?s=` is ignored on search.

## Category filters and sorting

The filter form (`form#sklepform`, `div.filters-open`) is turned into a URL by the site's
`fit()` script; the script below builds the same URL:

```
/<slug>/ + sorted(checked values).join(",") + ",filtry.html" + "?" + sorted(params).join("&")
```

| Piece | Form input | URL form | Meaning |
|---|---|---|---|
| Facet value | `input[name^=opcje_]` checkbox, `value="c,254,171,bosch"` | path, comma-joined | `c,<facet id>,<value id>,<slug>`. Facet 254 = Značka (brand); ids differ per facet |
| Delivery time | `value="pcr,cca-24-hodin"` | path | `cca-24-hodin` = Klikni a vyzvedni, `cca-5-pracovnich-dnu`, `cca-10-pracovnich-dnu`, `vice-nez-10-pracovnich-dnu` |
| Numeric range | `opcje_<id>[od]`, `opcje_<id>[do]` | path `i,<id>,<from>,<to>` | e.g. `i,425,5,10` = Max. výkon 5–10 W |
| Price | `cod`, `cdo` | `?c=<from>,<to>` (either side may be empty) | Kč |
| Labels | `label_nowosc` 1, `label_promocja` 2, `label_wyprzedaz` 6, `label_gazetka` 7 | `?t=2[,7]` | Novinky, Akce, Výprodej, Zboží z letáku |
| Keyword in category | `q` | `?q=<words>` | |
| Sort | `select onchange="sort(v,'s')"` | `?s=` | `pd` Nejvyhledávanější (default), `cg` Cena vzestupně, `cd` Cena klesající, `ng`/`nd` Název, `rg`/`rd` Realizační doba (delivery time) |

Values in one facet are ORed (Bosch 4 + Einhell 8 = 12 in `/aku-vrtacky/`); different
facets are ANDed. Facet blocks are `.type-filter`, title in `.title`, the label text carries
the count: `BOSCH (433)`. Filtering in the browser posts to `/ajax/…` (`filterProducts`)
and rewrites the URL with `history.pushState`; loading the URL directly gives the same list.

## Listing markup

| Selector | Holds |
|---|---|
| `div.sklep-produkt` | one product card (search adds `.sklep-produkt_wyszukiwarka`) |
| `a.jq-title` | name and product URL |
| `.jq-price` | current price, `657,30Kč / ks` (`.price-promotion` when on sale) |
| `.jq-old-price` | regular price during a promotion |
| `.jq-historical` | "Predchozí cena" |
| `input.product-data` | `data-id`, `data-jednostka` (unit), `data-stara-cena` (regular, empty unless on sale), `data-historia-cen` (prior price, filled on most cards) |
| `.type_offert_product > div` | badges; the visible ones lack class `hide` and the `_static` suffix: `Akce`, `Zboží z letáku`, `Výprodej`, `Novinka`, `Skvělý produkt` |
| `img.jq-image` | image (`data-original-src` on category cards) |

No stock and no rating on cards.

## Product page

- JSON-LD `Product`: `name`, `mpn` (= the order code), `brand` (a plain string, often
  missing), `image`, `offers.price` (the price paid, sale price included), `availability`
  (`InStock` even for "zboží na objednávku"; do not trust it).
- `.produkt-prawa`:
  - `p.cena .js-cena`: price; unit follows (`Kč / ks`, `Kč / m<sup>2</sup>`, `/ bm`).
  - `.js-cena-bazowa`: "Jednotková cena: 893,26 Kč / bal.", the price of one package, for
    goods priced per m² or metre but sold by the package. The quantity `select#changeCount`
    lists `1 bal. = 2.635 m2` and so on.
  - `.promocja_od_do`: "Akce platí od: 2026-11-28 do 2026-12-31 23:00".
  - `.cena_katalogowa .stara-cena`: "Naše běžná cena mimo propagační období" (regular
    price outside the promotion).
  - `.jq-historical`: "Predchozí cena", the lowest price of the 30 days before the discount.
- `.zakladka-opis .dane p` (`.label` / `.value`): `Značka`, `Kód:` (order code),
  `Dostupnost:` (`zboží je dostupné`, `zboží na objednávku`), `Předpokládaná lhůta dodání:`
  (`cca 5 pracovních dnů ( Klikni a vyzvedni - cca 24 hodin ) (Rychlé odeslání)`, `cca 10
  pracovních dnů`).
- `.zakladka-opis .cecha` (`.label` / `.value`): parameters.
- `.breadcrumbs a`: every category the product is filed under, in no order (the light chain
  had 14). Not a path.
- Delivery and payment are listed in the page text: courier 98 Kč, Zásilkovna 79 Kč,
  regional delivery 499–599 Kč (bulky goods), **Osobní odběr: <store> - 0 Kč** for every store.
- No ratings or reviews anywhere on the site. "Zeptejte se" is a question form.

## Stock per store

The page lists every store with a **Zkontrolovat** link; nothing is shown until clicked.

```
<div class="dostepnosc-w-sklepie-sklep">
  <span class="dostepnosc-w-sklepie-nazwa">Praha 10 - Michle</span>
  <span class="dostepnosc-w-sklepie-adres">Chodovská 1549/18</span>
  <a class="sprawdz_dostepnosc" data-id-sklepu="17" data-id-magazynu="23" data-kod-produktu="2705006">Zkontrolovat</a>
```

Clicking posts `id_sklepu=17&id_magazynu=23&kod_produktu=2705006` to
`ajaxLinks.sprawdzDostepnosc` (`/ajax/ocKovM2Uxp7l2dTEy-eqlsmmwqi8zNnoYuzk1trh2bB56KfHqbfP1OaW/`,
with an `X-CSRF-Token` header the page's wrapped `fetch` adds). Answer:

```json
{"status":1,"zapas":"2","error":"","sklep":{"id":17,"nazwa":"Praha 10 - Michle","adres":"Chodovská 1549/18","magazyn_wysylki":23,…}}
```

`zapas` is the quantity; the page shows only **k dispozici** + "objednat a vyzvednout"
(`zapas > 0`) or **nedostupný** + "zeptejte se na produkt". A positive `limit` makes the page
blank the box. Products that are e-shop only ("zboží na objednávku", e.g. a corner sofa)
have no store list at all.

Headless, verified 2026-12-08: keep one cookie jar for the run, GET the product page
(its inline script defines `ajaxLinks.get_e_data` and `ajaxLinks.sprawdzDostepnosc`), POST
`{"ls_cart": null}` as JSON to `get_e_data` → `{"edata": "<token>", "ls_clear": false, …}`,
then POST the form above with `X-CSRF-Token: <token>` and `X-Requested-With:
XMLHttpRequest`. The ajax paths are per-site hashes; read them from the page each run.

Store ids (`id_sklepu` / `id_magazynu`), the same on every product page seen:

| Store | Address | id_sklepu | id_magazynu |
|---|---|---|---|
| Praha 10 - Michle | Chodovská 1549/18 | 17 | 23 |
| Praha 5 - Stodůlky | Jeremiášova 1102 | 18 | 24 |
| Praha 9 - Letňany | Veselská 721 | 16 | 22 |
| Brno | Skandinávská 2 | 1 | 32 |
| Kladno | Unhošťská 3231 | 9 | 15 |
| Příbram II | Jinecká 321 | 19 | 30 |

All stores: Brno, České Budějovice, Cheb, Chomutov - Otvice, Frýdek-Místek, Hradec
Králové, Karlovy Vary (Dolní Kamenná 1004), Karlovy Vary 2 (Dolní Kamenná 1016/5, furniture),
Kladno, Mladá Boleslav, Most, Olomouc, Ostrava-Mariánské Hory, Pardubice, Plzeň, Praha 10 -
Michle, Praha 5 - Stodůlky, Praha 9 - Letňany, Příbram II, Tábor, Třebíč, Ústí nad Labem,
Znojmo. The Prague stores are open daily 8:00–20:00 (store pages, December 2026).

## Czech terms

| Czech | English |
|-------|---------|
| Odmítnout všechny / Povolit všechny | Decline all / Allow all (cookies) |
| Nebyly nalezeny žádné výsledky / Měli jste na mysli | No results / Did you mean |
| Bylo nalezeno N vhodných položek | N matching items found |
| Třídit podle: Nejvyhledávanější / Cena vzestupně / Cena klesající / Název / Realizační doba | Sort: most searched / price up / price down / name / delivery time |
| Filtrovat produkty / Značka / Stav / CENA od do | Filter / Brand / Label / Price from to |
| Akce / Zboží z letáku / Výprodej / Novinka / Skvělý produkt | Promotion / From the leaflet / Clearance / New / Great product |
| Akce platí od … do … | Promotion valid from … to … |
| Naše běžná cena mimo propagační období | Our regular price outside the promotion |
| Predchozí cena | Prior price (30-day low before the discount) |
| Jednotková cena … / bal. | Price per package |
| bm / m2 / ks / bal. | running metre / square metre / piece / package |
| Kód | Order code |
| Dostupnost: zboží je dostupné / zboží na objednávku | Available / made to order |
| Předpokládaná lhůta dodání | Estimated delivery time |
| Klikni a vyzvedni | Click and collect |
| Zkontrolujte dostupnost na prodejně / Zkontrolovat | Check availability in a store / Check |
| k dispozici / nedostupný | available / unavailable |
| objednat a vyzvednout / zeptejte se na produkt | order and collect / ask about the product |
| Osobní odběr | Pickup in person |
| Do košíku / Přidat do košíku | Add to cart |
