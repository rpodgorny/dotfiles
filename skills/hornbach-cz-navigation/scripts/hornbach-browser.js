// In-browser hornbach.cz reader, the fallback when plain HTTP gets the "Client Challenge" page: facet values on a
// listing, and every store's stock in one go on a product page. Navigate the tab first,
// decline the cookie dialog ("Použít jen nutné cookies"), then pass this whole async
// function to the browser tool's "evaluate in page" call. It clicks the page's own buttons
// ("Všechny filtry", "Zkontrolovat dostupnost v nejbližší prodejně"), as a shopper would.
//   listing (/s/… or /c/…): { page_url, total, store, facets: [{param, title, values|range}] }
//   product (/p/…):         { name, id, price, …, stores: [{store, address, distance, stock}] }
async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim() || null;
  const button = (root, re) => [...root.querySelectorAll('button')].find((b) => re.test(b.textContent.trim()));

  if (location.pathname.startsWith('/p/')) {
    const st = window.__ARTICLE_DETAIL_APOLLO_STATE__ || {};
    const p = Object.entries(st).find(([k]) => k.startsWith('Product:'))?.[1] || {};
    const dv = p.offerDV || {};
    const ra = p.offerRA || {};
    // The modal lists the selected store first, then the others by distance FROM THAT STORE.
    let modal = document.querySelector('section[data-testid=market-modal]');
    if (!modal) {
      button(document, /^Zkontrolovat dostupnost v nejbližší prodejně$/)?.click();
      for (let i = 0; i < 20 && !modal; i++) { await sleep(300); modal = document.querySelector('section[data-testid=market-modal]'); }
    }
    for (let i = 0; i < 20 && modal && /Načítání/.test(modal.querySelector('[aria-live]')?.innerText || ''); i++) await sleep(300);
    const stores = modal ? [...modal.querySelectorAll('a[href*="/moje-prodejna/prodejna-"]')].map((a) => {
      const lines = a.parentElement.innerText.split('\n').map((l) => l.trim()).filter(Boolean);
      const addr = [...a.parentElement.querySelectorAll('address div')].map((d) => clean(d.textContent));
      const dist = lines.indexOf('Vzdálenost:');
      return {
        store: lines[1] || null,
        address: addr.join(', ') || null,
        distance: dist >= 0 ? lines[dist + 1] : null,  // from the selected store, not from you
        stock: lines.find((l) => /k dispozici|není|nelze|vyprodáno/i.test(l)) || null,
        selected: dist < 0,
      };
    }) : null;
    const loc = ra.articleLocation || {};
    return {
      name: p.title ?? clean(document.querySelector('h1')?.textContent),
      id: p.abstractProductId ?? null,
      price: p.defaultPrice?.price ?? null,
      unit: p.defaultPrice?.unit ?? null,
      was: p.originalPrice?.price ?? null,
      unit_price: p.basicPrice ? { price: p.basicPrice.price, unit: p.basicPrice.unit } : null,
      rating: p.rating?.reviewCount ? p.rating.averageRating : null,
      reviews: p.rating?.reviewCount ?? null,
      online: dv.canBeAddedToCartText ?? null,
      delivery: dv.deliveryTimeText ?? null,
      seller: dv.merchant?.name ?? null,
      reserve: ra.canBeAddedToCartText ?? null,
      aisle: [loc.areaAisle, loc.rackSection].filter(Boolean).join(', ') || null,
      stores,
      url: p.url || location.href,
    };
  }

  // Listing. Facet ids come from the server state; values only from the rendered dialog.
  const st = window.__APOLLO_STATE__ || {};
  const root = st.ROOT_QUERY || {};
  const payload = Object.entries(root).find(([k]) => /^(search|category)Listing\(/.test(k))?.[1] || {};
  const ids = Object.fromEntries((payload.filterList || []).map((f) =>
    [f.title, (f.filterType === 'RANGE_VALUE' ? 'r.' : 'f.') + f.filterId]));
  button(document, /^Všechny filtry$/)?.click();
  let dlg = null;
  for (let i = 0; i < 20 && !dlg; i++) {
    await sleep(300);
    dlg = [...document.querySelectorAll('[role=dialog]')].find((d) => /Filtrovat podle/.test(d.textContent));
  }
  const facets = [];
  for (const b of dlg ? [...dlg.querySelectorAll('button[aria-expanded]')] : []) {
    if (b.getAttribute('aria-expanded') !== 'true') { b.click(); await sleep(600); }
    const panel = document.getElementById(b.getAttribute('aria-controls')) || b.parentElement;
    const title = clean(panel.id) || clean(b.textContent);
    const boxes = [...panel.querySelectorAll('input[type=checkbox]')];
    const range = [...panel.querySelectorAll('input[type=text], input:not([type])')].map((i) => i.value);
    facets.push({
      param: ids[title] || null,
      title,
      // "Konstsmide(46)": the URL value is the label without the count
      values: boxes.length ? boxes.map((c) => {
        const m = (clean(c.closest('label')?.textContent || c.getAttribute('aria-label')) || '').match(/^(.*?)\s*\((\d+)\)$/);
        return { value: m ? m[1] : null, count: m ? +m[2] : null, checked: c.checked, disabled: c.disabled };
      }) : null,
      range: range.length ? range : null,
    });
  }
  if (dlg) [...dlg.querySelectorAll('button')]
    .find((b) => b.getAttribute('aria-label') === 'Zavřít' || b.textContent.trim() === 'Zavřít')?.click();
  return {
    page_url: location.href,
    total: payload.articleCount ?? null,
    store: st[root.store?.__ref]?.name ?? null,
    facets,
  };
}
