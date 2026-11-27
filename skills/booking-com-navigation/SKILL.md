---
name: booking-com-navigation
description: booking.com accommodation search — filter and sort the listing, then check every requirement against guest reviews, breakfast type and room amenities before ranking the offers. Use when the user names booking.com, or asks to find, compare or vet a hotel, pension or apartment for a trip.
---

# booking.com

Accommodation search. The site's own copy sells: property highlights, star counts and
badges like "Want a great night's sleep?" (which grades mattresses, not noise). What the
site does hold is thousands of guest reviews per property, keyword-searchable through one
API call. So every requirement the user states arrives in the answer carrying **evidence**:
a review quote, a room-amenity line, or an explicit "unverified".

Drive with the Chrome tools (see the `claude-in-chrome` skill). Keep one booking.com tab
open and run every `fetch` and GraphQL call from that page's context, so its cookies and
CSRF token apply. The first search URL may bounce through a challenge parameter and land
fine; a 502 clears on reload.

URLs, filters, card selectors, page markers, the review-probe payload and the endpoints
that no longer exist are in [`references/site.md`](references/site.md).

## The pass

1. **List.** Build the search URL from the dates, occupancy and any hard filter (breakfast,
   free cancellation), sorted by price. Read all cards on the page: name, slug, price,
   distance, score, review count, and the room type offered for those dates. Prices are
   totals for the whole stay.
2. **Property pages.** Fetch every candidate's page in one loop and pull, from the rendered
   text rather than the raw HTML: breakfast type, the review-derived breakfast label, room
   amenities for those dates, hotel id, coordinates, and the review-summary bullets with
   their mention counts and sentiment. Those bullets are the fastest read on a property:
   they name the dimension guests actually talk about and how many said it.
3. **Probe the reviews.** Turn each requirement into keywords and run them through the
   ReviewList query, one call per property per keyword. `reviewsCount` comes back as the
   number of matching reviews, which is a signal by itself: 42 hits on *klid* against 3 on
   *hluk* is a quiet hotel. Probe in English **and** in the local language, since guests
   write in both and each set holds complaints the other does not. Keep the verbatim
   snippets with their dates and scores.
4. **Look at the rooms.** Judgements about decor, light and space come from photos. Build a
   contact sheet in the browser (replace the document body with a grid of gallery images,
   a few per property) and screenshot it, instead of opening galleries one by one.
5. **Rank and re-verify.** Re-run the search immediately before delivering: prices and
   availability move daily, and hardest on the check-in date itself. Present each offer with
   its price, distance, the evidence per requirement, and the direct booking link carrying
   the dates and occupancy.

**Done when** every requirement, for every candidate presented, is backed by a quote, an
amenity line, or is marked unverified. A property with two guests contradicting each other
about the same thing is reported as contradictory, not averaged into a verdict.

## Traps

- **Raw-HTML string matching lies.** The page ships a JavaScript dictionary of every label
  the site can render, so `"Buffet"`, `"Blackout curtains"` and `"Breakfast options"` all
  match on properties that offer none of them. One search for breakfast options came back
  with "Game drives" and "Walking safari". Parse with `DOMParser`, drop `script` and
  `style`, and read `textContent`.
- **Silence is not evidence.** Zero hits for *curtain* on a property with few English
  reviews means the probe found nothing, not that the curtains are fine. Probe the local
  language before concluding anything, then say "no data" if it stays empty.
- **Throttling looks like an empty result.** Rapid GraphQL loops return `data` without a
  result object rather than an error. Sleep between calls, retry with backoff, and treat a
  missing `reviewsCount` as "retry", never as zero.
- **Address lines can belong to a chain's head office** (a Brno Marriott listing carrying a
  Maryland street address). Take `latitude` / `longitude` for anything map-related.
- **Tall screenshots time out.** Keep a contact sheet to roughly seven rows; past that,
  `Page.captureScreenshot` fails and the whole call has to be redone smaller.
- **Big script results are rejected.** Anything over ~100k characters must go to disk via
  `filePath` and be parsed from the shell.
- **A loop over twenty properties outruns the 120s tool window** and continues as a
  background task, reporting when it lands. That is the normal path, not a failure: write
  the results to a file and keep working while it runs.
