# zbozi.cz site mechanics

Layout and labels as observed on the live site. Verified 2026-02-01; re-check any
selector or parameter that stops behaving, and update this file when it moves.

## Cookie consent

Seznam.cz branded dialog on first visit. **Souhlasím** grants free access with
personalised ads; the paid ad-free options are the alternative.

## Search

- Search bar at the top, placeholder "Zboží je boží", element `search "Vyhledat"`.
- Autocomplete suggestions appear while typing.
- Enter, or the red search button, executes.

## Pagination

- Page indicator reads **"X / Y"**, current over total.
- **"Další výsledky"** goes to the next page.
- URL parameter: `?strana=2`, `?strana=3`, and so on. Read the total first.

## Category navigation

- Homepage shows main categories with icons and dropdown arrows; **"Zobrazit další"**
  expands the full set, **"Zobrazit méně"** collapses it.
- Subcategories sit at the top of a category page, again behind "Zobrazit další".
- Categories nest up to 5 levels.
- Breadcrumbs at the top (`< Elektronika`) walk back up.
- URLs mirror the hierarchy: `/elektronika/tv-a-audio-video/audio/sluchatka/`.
- `/kategorie/` lists the whole tree, in expandable sections (˄/˅).

## Filtering

- **"Filtr"** opens the panel; **"Zobrazit produkty"** applies;
  **"Smazat všechny filtry"** clears.
- Common filters: Cena, Pouze skladem, Výrobce. Others vary by category.
- Manufacturer list is searchable through the "Hledat značku" field.
- URL parameters: `?vyrobce=X`, `?dostupnost=pouze-skladem`.

## Sorting

Sort button (arrows icon) sits next to Filtr.

| Option | Meaning | Parameter |
|---|---|---|
| Podle oblíbenosti | by popularity (default) | (none) |
| Od nejlevnějšího | cheapest first | `?razeni=nejlevnejsi` |
| Od nejdražšího | most expensive first | `?razeni=nejdrazsi` |

Price sorting on a broad term surfaces accessories ahead of products. The workarounds
are in `SKILL.md`.

## Product detail page

- Reached by clicking the product name or image in a listing.
- **"Doporučené nabídky"** compares offers across shops.
- **"Všechny parametry"** expands the full specification table, which is where weight
  and volume live.
- **"Do obchodu"** leaves for the shop's own product page.
- **"Hlídat"** watches the price, **"Porovnat"** adds to a comparison.
- Variants (storage size and similar) are clickable buttons on the same page.

## Czech terms

| Czech | English |
|-------|---------|
| Vyhledat | Search |
| Zobrazit další | Show more |
| Zobrazit méně | Show less |
| Filtr / Filtrování | Filter / Filtering |
| Cena | Price |
| Pouze skladem | In stock only |
| Výrobce | Manufacturer |
| Porovnat ceny | Compare prices |
| Do obchodu | Go to shop |
| Skladem | In stock |
| Nejlevnější | Cheapest |
| Další výsledky | Next results |
| Všechny parametry | All parameters |
| Hlídat | Watch (price) |
| Souhlasím | I agree |
| Hmotnost | Weight |
| Strana | Page |
