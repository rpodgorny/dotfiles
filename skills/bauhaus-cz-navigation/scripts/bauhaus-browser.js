// In-browser bauhaus.cz reader, the fallback for when plain HTTP stops answering. Open a
// product page, decline cookies, wait for the price to render, then pass this whole
// function to the browser tool's "evaluate in page" call. It reads the page's own Vue store
// (the same catalog document bauhaus.py gets) and fetches store stock from the same
// endpoint, so it returns the fields of `bauhaus.py product`.
async () => {
  const store = document.querySelector('#app')?.__vue__?.$store;
  if (!store) return { error: 'no Vue store on this page (#app.__vue__.$store) - layout changed' };
  const p = store.state.product?.current;
  if (!p?.sku) return { error: 'not a product page, or it has not loaded yet' };
  const num = (x) => (x == null ? null : Math.round(+x * 100) / 100);
  const names = Object.fromEntries((store.state.stores?.stores || [])
    .map((s) => [s.warehouse_identifier, s.name]));
  const res = await fetch(`/api/ext/vaimo-storelocator/stocks-api/indice/vue_storefront_catalog/sku/${p.sku}`)
    .then((r) => r.json()).catch(() => ({}));
  const stock = (res.result || []).map((r) => ({
    store: names[r.code] || r.code, code: r.code, qty: r.status === '1' ? num(r.qty) : 0,
  })).sort((a, b) => b.qty - a.qty);
  const h = p.history_min_price || {};
  const selected = store.state.stores?.selectedStore;
  return {
    name: p.name,
    sku: p.sku,
    spec: p.produktklammerung || null,
    price: num(p.final_price_incl_tax ?? p.price_incl_tax),
    was: h.percentage_discount ? h.min_price : null,       // struck-through next to "Ušetříte N%"
    discount_pct: h.percentage_discount || null,
    tier_prices: (p.tier_prices || []).map((t) => ({ from_qty: t.qty, price: t.value })),
    online: (p.stock?.qty || 0) > 0 ? 'Dostupné online' : 'Nedostupné online',
    labels: p.labels || [],
    stores: stock,
    stores_in_stock: stock.filter((s) => s.qty > 0).length,
    selected_store: selected?.name || null,                // the "Vyberte prodejnu" choice
    rating: document.querySelector('a[href="#reviews"]')?.textContent.match(/Hodnocení ([\d.]+)/)?.[1] ?? null,
    url: location.href,
  };
}
