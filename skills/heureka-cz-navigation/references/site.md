# heureka.cz site mechanics

Observed on the live site, verified 2026-11-29. Re-check anything that stops behaving and
update this file when it moves.

## Access

Plain `curl` gets a 403 (≈41 KB block page). `curl_cffi` with `impersonate="chrome"`,
`"firefox"` or `"safari"` all received the real page. No cookies needed.

## URLs

| What | URL |
|---|---|
| Search | `https://www.heureka.cz/?h[fraze]=<query>` (`h%5Bfraze%5D=`) |
| Page N | add `&f=N` |
| Sort | add `&o=3` cheapest, `&o=4` most expensive, `&o=6` most reviews; none = relevance |
| Category | `https://<category>.heureka.cz/` (e.g. `zakladni-desky.heureka.cz`) |
| Product | `https://<category>.heureka.cz/<slug>/` |
| Shop exit | `https://www.heureka.cz/exit-click-web?...` (the **Do obchodu** redirect) |

The highest `f=` among the pagination links is the page count.

## Search result cards

`li.c-product-list__item`, 24 per page, some of them banners. Class names are CSS
modules with a version and hash (`__13-9-0__I7TPW`), so match the stable middle part.

| Field | Layout A (`Product-module_…`) | Layout B (`ProductCardV2-module_…`) |
|---|---|---|
| Title | `h3` `c-product__title`, link inside | `h3` `c-product-card__title` |
| Price | `div` `c-product__price__…`: `2 879 – 4 008 Kč` | `span` `c-product-card__price__…`: `od 263 Kč` |
| Shops | `a.c-product__shops`: `v 5 obchodech` | `span` `c-product-card__shops__…` with a link inside |
| Category | not on the card | `a` `c-product-card__category__…` |

Layout B showed up on price-sorted pages; layout A on relevance. Both can come back for
the same URL.

## Product page

- JSON-LD in an `@graph`: `BreadcrumbList`, and `Product` with `brand`, `category` (path
  with `/`), `aggregateRating` (`ratingValue` in percent, `ratingCount`), `offers`
  (`AggregateOffer`: `lowPrice`, `highPrice`, `offerCount`, and an **incomplete**
  `offers` list), `additionalProperty` (parameter name/value pairs) and `review`.
- Offer rows: `[data-testid="Offer List Container"] > section`. The first container
  holds the top offer, often **Koupit přes Heureku**; the second holds the rest.
  - Shop: `[data-testid="Offer Shop Logo Exit"]` `aria-label` = `Do obchodu <Shop>`.
  - Price: `.c-offer__price`. Delivery: `.c-offer__price-desc` (`Doprava zdarma`,
    `Doprava od 99 Kč`).
  - Availability in the row text: `Skladem`, `Do 3 dnů`, …
  - Link: `[data-testid="Offer Exit Button"]` `href`.
  - Shop rating in the row text: `98% ( 6 390 ×)`.

## Czech terms

| Czech | English |
|-------|---------|
| Seřadit | Sort |
| Relevance / Nejlevnější / Nejdražší / Nejvíce recenzí | Relevance / Cheapest / Most expensive / Most reviews |
| v 5 obchodech / ve 2 obchodech | in 5 shops / in 2 shops |
| od | from (price) |
| Porovnat ceny | Compare prices |
| Do obchodu | Go to shop |
| Koupit přes Heureku | Buy through Heureka |
| Doprava zdarma / od | Free delivery / delivery from |
| Skladem | In stock |
| Do 3 dnů | Within 3 days |
| recenzí | reviews |
