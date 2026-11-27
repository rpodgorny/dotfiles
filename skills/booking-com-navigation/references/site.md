# booking.com mechanics

Observed on the live site, verified 2026-08-29. Re-check anything that stops behaving and
update this file when it moves.

## Search URL

```
https://www.booking.com/searchresults.en-gb.html
  ?ss=Brno%2C+South+Moravia%2C+Czech+Republic
  &checkin=2026-08-29&checkout=2026-08-31
  &group_adults=1&no_rooms=1&group_children=0
  &nflt=mealplan%3D1
  &order=price
```

- `nflt` carries the facet filters, `%3D` separating name from value, `%3B` between
  several. `mealplan=1` is breakfast included.
- To learn any other facet value, apply the filter in the UI once and read
  `data-filters-item` off the checkboxes (`popular:mealplan=1`, `mealplan:mealplan=9`); the
  same string goes into `nflt`. `input:checked` inside that element confirms a filter from
  the URL actually took.
- `order=price` sorts cheapest first. Results paginate at 25 cards.
- A fresh URL may land with `chal_t=...&force_referer=` appended; the page is still good.
  A 502 error page clears on reload.

## Search result cards

`[data-testid="property-card"]`, and inside each:

| Selector | Holds |
|---|---|
| `[data-testid="title"]` | property name |
| `[data-testid="distance"]` | "2.5 km from centre" |
| `[data-testid="review-score"]` | score, wording, review count |
| `[data-testid="price-and-discounted-price"]` | **total for the whole stay** |
| `[data-testid="recommended-units"]` | room type, bed, A/C, meal plan, "1 left at this price" |
| `a[href*="/hotel/"]` | property URL; the slug sits in `/hotel/<cc>/<slug>.html` |

## Property page

Fetch `https://www.booking.com/hotel/<cc>/<slug>.en-gb.html` with the stay parameters
appended, from an open booking.com tab, `credentials:'include'`. Twenty in one loop is fine.

Read from the rendered text (`DOMParser`, remove `script`/`style`, then `textContent`):

- `Breakfast info <types>` — the real distinction. **Buffet** is a served breakfast;
  **Continental** alone is the bread-and-fridge kind.
- `<Exceptional|Superb|Fabulous|Very good|Good> breakfast` — the review-derived grade.
- `Property highlights` block, and `Rooms with: ... Quiet street view`.
- Room amenities for the searched dates: `Blackout curtains`, `Soundproof`,
  `Air conditioning`. Present here means this property offers it, unlike a raw HTML match.

Read from the raw HTML by regex:

- `"ReviewSummaryBullet","description":"...","numberOfMentions":N,"sentiment":"POSITIVE|NEGATIVE|MIXED"`
  — the generated review digest. Descriptions carry `<b>` around the dimension name.
- `"positiveText":"..."` / `"negativeText":"..."` — around ten featured reviews.
- `"hotelId":(\d+)` — needed for the review probe.
- `"latitude":(-?\d+\.\d+)` / `"longitude"` — trustworthy, unlike `addressLine1`, which on
  chain properties is the head office.
- `https://cf\.bstatic\.com/xdata/images/hotel/[a-z0-9]+/\d+\.jpg\?k=[a-z0-9]+&o=` — gallery
  images. The path segment is the size: swap it for `max300`, `max500`, `max1024x768`.
  These load fine in an `<img>` and download over plain HTTP with a browser User-Agent.

## The review probe

`POST /dml/graphql?lang=en-gb` from a booking.com page. A trimmed hand-written query is
accepted, so ask only for what you need:

```js
const H = {'content-type':'application/json', 'x-apollo-operation-name':'ReviewList',
  'apollographql-client-name':'b-property-web-property-page', 'x-booking-site-type-id':'1',
  'x-booking-context-action-name':'hotel', 'x-booking-context-aid':'304142',
  'x-booking-topic':'capla_browser_b-property-web-property-page'};
const query = `query ReviewList($input: ReviewListFrontendInput!) {
  reviewListFrontend(input: $input) { ... on ReviewListFrontendResult {
    reviewsCount
    reviewCard { reviewScore reviewedDate
      textDetails { positiveText negativeText }
      bookingDetails { roomType { name } } __typename } __typename } __typename } }`;
const body = {operationName:'ReviewList', extensions:{}, query, variables:{input:{
  hotelId: 79634, ufi: -542184, hotelCountryCode:'cz', sorter:'MOST_RELEVANT',
  filters:{text:'závěs'}, skip:0, limit:10}}};
```

- `filters.text` is a full-text search over that property's reviews, matching in **any**
  language, with the hit wrapped in `<mark>` in the returned text.
- `reviewsCount` is the number of reviews matching the keyword, not the property total.
- `ufi` is the destination id. The field is required (omit it and the call fails
  `VALIDATION_INVALID_TYPE_VARIABLE`) but the value does not change the result: `0` returns
  the same reviews as the real one. Grab the real id from `dest_id=` in the search page
  HTML if you want it honest.
- Only the `ReviewListFrontendResult` fragment exists. Naming an error type fails
  validation with `Unknown type "ReviewListFrontendError"`.
- Loops get throttled into returning `data.reviewListFrontend` without `reviewsCount`.
  Around 0.5s between calls, backoff retries, and batches of about ten properties survive.

Keyword pairs that earn their place, English and Czech: noise/hluk, quiet/klid,
curtain/závěs, blackout/zatemnění, dark/tmavý, street/ulice, sleep/spánek, blinds/žaluzie.

**Rediscovering the payload** if it changes: open a property page at `#tab-reviews`, click
**Read all reviews**, then `list_network_requests` filtered to `xhr`/`fetch`, and dump the
`/dml/graphql` call whose `x-apollo-operation-name` is `ReviewList` with
`get_network_request` (write request and response to files, they are large).

## Retired endpoints

`/reviewlist.html` and `/reviewlist.en-gb.html`, with any combination of `pagename`, `cc1`,
`rows`, `offset`, `sort`, return **404** behind a normal-looking error page. Reviews only
come from the GraphQL call above.

## Booking links for the report

`https://www.booking.com/hotel/<cc>/<slug>.<lang>.html?checkin=...&checkout=...&group_adults=...&no_rooms=1&group_children=0`
opens the property with the stay preselected. `.cs.html` serves Czech, `.en-gb.html` English.
