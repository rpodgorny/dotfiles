---
name: bazos-cz-navigation
description: bazos.cz classifieds (second-hand, private sellers) — browse category listings, search by keyword, price range and distance, sort, page, and read single ads, headless. Use when the user names Bazoš or bazos.cz, or asks what something sells for used, or wants a second-hand one near them in the Czech Republic.
---

# bazos.cz

The biggest Czech classifieds site: private sellers, used goods, one ad per item. There
is no product page and no price comparison; every ad is its own listing with its own
condition, place and seller. The work is finding the ads that really are the item, then
reading each one, because the title and price alone say little.

For the new price of the same thing, follow up with `alza-cz-navigation`, or with
`zbozi-cz-navigation` for the whole market. A used price only means something next to it.

Plain HTTP gets everything: no challenge, no cookies, no browser.
[`scripts/bazos.py`](scripts/bazos.py) needs only BeautifulSoup:
```
S=<this skill's base directory>/scripts/bazos.py
uv run --with beautifulsoup4 python -I $S categories elektro
uv run --with beautifulsoup4 python -I $S list https://elektro.bazos.cz/vysavace/ [--page 2]
uv run --with beautifulsoup4 python -I $S search roborock qrevo [--section elektro] [--category vysavace] \
    [--min 3000] [--max 9000] [--psc 14900 --radius 25] [--sort newest|cheapest|priciest|views] [--page 2]
uv run --with beautifulsoup4 python -I $S search --section elektro --category vysavace --psc 14900 --radius 10 --max 3000
uv run --with beautifulsoup4 python -I $S ad <ad URL>
```
Every command prints a summary line (`total`, `pages`) and then one JSON line per ad.
`search` with no words is the category (or section, or the whole site) filtered by
place, price and sort alone; `list` is the same category unfiltered, newest first.

URL patterns, parameters, selectors and the Czech labels are in
[`references/site.md`](references/site.md).

The user has chosen to ignore robots.txt, so search and all its parameters are in
scope. Fetch the pages the question needs, one at a time (the script spaces its runs by
a second). Contacting the seller is the user's: give them the ad link and leave the
phone and e-mail reveal endpoints alone.

## The pass

1. **Category.** Find where the item lives: `categories <section>` lists them
   (`elektro` → `vysavace`, `pc` → `notebooky`, `mobil` → `mobily`). An ad URL's subdomain
   also tells you its section.
2. **Search inside it.** `search` with `--section` and `--category`, plus `--min` and
   `--max` when the user gave a budget, and `--psc` with `--radius` when they want
   pickup. The user's home is **PSČ 14900** (Praha-Háje): use `--psc 14900` when they
   say "near me", "nearby" or "for pickup" without naming a place. For all of Prague use
   `--psc 11000 --radius 20`. Read every page while `pages` is small (up to about 5);
   past that, narrow the query, the radius or the price range instead of paging on.
3. **Filter by reading.** Drop wanted ads (`Koupím` in the title), parts and accessories
   (`náhradní díly`, `příslušenství`, `nabíjecí stanice` alone), and other models that
   matched loosely. Do it on title plus `snippet`, not on price.
4. **Ad detail.** `ad` every candidate that could win: the full description carries
   condition, age, receipt or warranty ("doklad", "v záruce do …"), what is included,
   pickup or shipping, and defects.
5. **Report** title, price (or the text when there is no number), date, town, the
   condition facts from the description, and the ad URL. Put the new price beside it when
   it is known.

**Done when** each ad presented has its detail page read, and each listing or search
either reached its last page or says how many it left unread.

## Traps

- **TOP ads float to the top.** Paid ads (`top: true`) sit first on page 1 of a listing
  and of a newest-first search, whatever their date. "First result" means "paid for",
  not "newest" or "best".
- **Price sorting drops ads without a number.** With `--sort cheapest`, ads priced
  "V textu", "Dohodou" or "Nabídněte" did not appear on any page, although the unsorted
  search lists them. Run the unsorted search too before saying there is nothing cheaper.
- **Prices are asks, not sales.** A listing can sit for months, and TOP ads carry the
  date they were last promoted. Many `views` on an ad that is still up usually means it
  is overpriced.
- **Every word must match,** in title or text, so a long model name loses ads that spell
  it differently (`Qrevo SPro`, `Q Revo`). Start broad (`roborock qrevo`) and filter by
  reading.
- **Wrong categories are common.** A robot vacuum turned up under `dum` (home and garden)
  instead of `elektro`. For a thorough sweep, also search without `--section`.
- **Scams.** Bazoš is a well-known venue for fake sellers: prices far below the market,
  "only shipping, pay in advance", requests to move to WhatsApp, or a "courier" payment
  link. Flag such ads to the user instead of recommending them.
- **A deleted ad answers HTTP 410**, and the script says so. Ads disappear quickly; a link
  from yesterday may be gone.
