# bazos.cz site mechanics

Observed on the live site, verified 2026-12-08. Re-check anything that stops behaving and
update this file when it moves.

## Access

- Plain HTTP works: `curl` with or without a browser User-Agent gets the full page. No
  Cloudflare, no consent wall in the HTML, no cookies needed.
- Search and every search parameter answer plain HTTP the same way. robots.txt is
  ignored by the user's choice. The phone/mail reveal endpoints (`ad-phone.php`,
  `ad-mail.php`, `idphone=`, `idmail=`) are left alone: contacting a seller is the user's.

## Sections and URLs

Each top-level section is its own subdomain: `auto`, `deti`, `dum`, `elektro`, `foto`,
`hudba`, `knihy`, `mobil`, `motorky`, `nabytek`, `obleceni`, `ostatni`, `pc`, `prace`,
`reality`, `sluzby`, `sport`, `stroje`, `vstupenky`, `zvirata`. `www` means all of them.

| What | URL |
|---|---|
| Section front page (lists its categories) | `https://<section>.bazos.cz/` |
| Category listing | `https://<section>.bazos.cz/<category>/` (e.g. `elektro.bazos.cz/vysavace/`) |
| Category listing, page N | `https://<section>.bazos.cz/<category>/<(N-1)*40>/` |
| Search, all sections | `https://www.bazos.cz/search.php?hledat=<q>&rubriky=www&hlokalita=&humkreis=25&cenaod=&cenado=&order=&crz=<offset>` |
| Search, one section | `https://<section>.bazos.cz/<offset>/?hledat=<q>&hlokalita=&humkreis=25&cenaod=&cenado=&order=` |
| Search, one category | `https://<section>.bazos.cz/<category>/<offset>/?hledat=<q>&...` |
| Ad | `https://<section>.bazos.cz/inzerat/<id>/<slug>.php` |

- `search.php` with `rubriky=<section>` answers **301** to the section form above and
  **drops `order=`** on the way. Build the section URL directly.
- **`kitx=ano`** is what the search form adds on submit. It resets the offset: a page-2
  URL that carries it returns page 1. Leave it out of paging URLs.
- Offsets step by 40. The first page has no offset segment. A page past the end answers
  **404** on the section form, or an empty listing headed "Zobrazeno 41-40" on the
  category form.
- A deleted or expired ad answers **HTTP 410**.

## Search parameters

| Param | Meaning |
|---|---|
| `hledat` | query; every word must match title or text. **Empty works**: the whole category, section or site, filtered by the other parameters |
| `hlokalita` | postcode (`14900`, no space) or town, the centre of the radius; empty = whole country |
| `humkreis` | radius in km around `hlokalita` (form default 25) |
| `cenaod`, `cenado` | price range in Kč |
| `order` | empty = newest first, `1` = cheapest, `2` = most expensive, `3` = most viewed |
| `crz` | offset on `search.php` (the section and category forms use the path offset instead) |

Sorting is JavaScript in the page (clicking **Cena** or **Zobrazeno** sets `order` and
resubmits the form), but the resulting URLs work headless.

## Listing markup

40 ads per page.

| Selector | Holds |
|---|---|
| `.listainzerat` | "Zobrazeno 1-40 inzerátů z 2 793" (range and total) |
| `div.inzeraty` | one ad card |
| `h2.nadpis a` | title and ad URL (absolute, on the ad's own section subdomain) |
| `.velikost10` | "- TOP - [29.11. 2026]": the date, and the TOP badge when paid |
| `.ztop` | TOP badge; its `title` says until when ("TOP 1x Platí do 6.12. 2026") |
| `.popis` | first lines of the description |
| `.inzeratycena` | price: "8 900 Kč", or text: "V textu", "Dohodou", "Nabídněte" |
| `.inzeratylok` | town, `<br>`, postcode |
| `.inzeratyview` | view count, "122 x" |
| `.strankovani a` | pager links |

## Ad page

No JSON-LD. `og:title`, `og:description` and `og:image` are present.

| Selector | Holds |
|---|---|
| `h1.nadpisdetail` | title |
| `.inzeratydetnadpis .velikost10` | date and TOP badge |
| `.popisdetail` | full description |
| `td.listadvlevo` | table rows: Jméno (seller's display name), Telefon (masked), Lokalita, Vidělo (views), Cena |
| `.carousel img` | photos; full size in `data-flickity-lazyload`, path `/img/<n>/<last3>/<id>.jpg`; thumbnails use `/img/<n>t/` |
| `.drobky` | breadcrumb: Hlavní stránka > Section > Category > Inzerát č. <id> |

## Czech terms

| Czech | English |
|-------|---------|
| Hledat | Search |
| Lokalita / Okolí | Location / Radius |
| Cena od / do | Price from / to |
| Zobrazeno | Shown (also the view-count column) |
| Vidělo: N lidí | Seen by N people |
| Dohodou | Price by agreement |
| V textu | Price in the text |
| Nabídněte | Make an offer |
| Zdarma / Daruji | Free / Giving away |
| Koupím | Buying (a wanted ad, not a sale) |
| Vyměním | Will swap |
| TOP | Paid promotion |
| Předchozí / Další | Previous / Next |
| Inzerát č. | Ad no. |
