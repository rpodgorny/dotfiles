---
name: zbozi-cz-navigation
description: zbozi.cz product search — sweep keyword results and category listings for the best match, compare offers across shops, rank by price per unit. Use when the user names zbozi.cz, or asks to find, compare or price-check a product on the Czech market.
---

# zbozi.cz

Czech price-comparison site, owned by Seznam.cz. Products live in two independent
places, keyword results and category listings, and neither one contains the other.
Covering both is a **sweep**, and the sweep is the whole skill.

Drive the site with the Chrome tools (see the `claude-in-chrome` skill). First visit
puts up a Seznam cookie wall: click **Souhlasím**.

Site mechanics (URLs, pagination, filters, sorting, the Czech labels) are in
[`references/site.md`](references/site.md).

## The sweep

Thoroughness beats speed here. The cheapest offer is routinely not on page 1, and
bulk packs and unknown brands sit deeper still.

1. **Keyword.** Search the user's term. Collect every product from pages 1 through 5,
   or all of them if there are fewer. Read the breadcrumb on each result and note the
   category it names.
2. **Categories.** Visit each category the breadcrumbs named, plus any subcategory
   that fits, and collect pages 1 through 5 of each. Category listings carry products
   the keyword search never returns.
3. **Alternate terms.** Two or three variants, swept the same way. The ones that pay:
   diacritics dropped (`sluchatka` for `sluchátka`), a synonym (`notebook`/`laptop`,
   `mobil`/`telefon`), brand plus category instead of a product name (`Apple sluchátka`
   for `AirPods`), generic instead of specific, singular against plural, and a model
   name cut short (`iPhone 15 Pro` for `iPhone 15 Pro Max 256GB`).
4. **Detail pages.** Open each candidate that could plausibly win. Take the lowest
   price from **Doporučené nabídky**, the weight or size, and the **Do obchodu** link
   belonging to that offer.
5. **Rank.** Merge everything found, compute the per-unit price wherever the products
   differ in size (dishwasher powder ranks by price per kg, not per box), rank by the
   user's criterion, and present the top 10 to 20.

Every product presented carries: name, key specs, lowest price, weight or size, and
the direct **Do obchodu** link.

**Done when** every query and every category from steps 1 to 3 has been read to page 5
or exhausted, and every plausible winner has a detail page behind it.

**Ceiling.** Stop at roughly 25 detail pages. Past that, rank the rest on listing
prices and name the candidates left unopened. A sweep that stopped short of the
criterion above, for any reason, says so in the results instead of reading as complete.

## The price-sorting trap

Sorting a broad term by price (`?razeni=nejlevnejsi`) floats accessories over the
product: cases, bags, cables and adapters are cheaper than the notebook, so they fill
the first pages. Three ways out, in order of how well they work:

- Sweep a narrow subcategory and sort inside that.
- Filter first (manufacturer, specs), then sort.
- Stay on default popularity sorting and read deeper.
