// In-browser mironet.cz reader for what the headless script cannot get: product detail
// (warranty, sale note, P/N). Navigate the tab to a product or listing page first, wait for the stock lines
// to fill in (a second or two), then pass this whole function to the browser tool's
// "evaluate in page" call. It reads the rendered page, so it needs no URLs.
//   product page (…+dp<id>/): one detail object
//   search or category page:   { page_url, total, items: [...] } with each item's stock
() => {
  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim() || null;
  const czk = (s) => { const d = (s || '').split(',')[0].replace(/\D/g, ''); return d ? +d : null; };
  const txt = (root, sel) => clean(root.querySelector(sel)?.textContent);

  // Stock comes as up to three lines: sklad1 (headline: delivery date, or which stores
  // hold it), sklad6 (quantity, "u dodavatele" = at the supplier), sklad4 (short form).
  const stock = (root) => {
    const s = root.querySelector('.skladovost');
    if (!s || !s.querySelector('[class^=sklad]')) return { stock: null, stock_qty: null, loaded: false };
    return { stock: txt(s, '.sklad1') || txt(s, '.sklad4'), stock_qty: txt(s, '.sklad6'), loaded: true };
  };

  if (/\+dp\d+/.test(location.pathname)) {
    const ld = [...document.querySelectorAll('script[type="application/ld+json"]')]
      .map((s) => { try { return JSON.parse(s.textContent); } catch { return {}; } });
    const p = ld.find((d) => d['@type'] === 'Product') || {};
    const crumbs = ld.find((d) => d['@type'] === 'BreadcrumbList');
    const info = clean(document.querySelector('.product_info')?.innerText) || '';
    const field = (label) => (info.match(new RegExp(`${label}:?\\s*(.+?)(?= (Kód|Výrobce|Záruka|P/N):|$)`)) || [])[1] || null;
    const box = document.querySelector('.product_nakupni_udaje .pnu-content') || document;
    const badges = [...document.querySelectorAll('#PDLeft .ikonyAkceBox')].map((b) => clean(b.textContent));
    // Sold out: no stock block and no JSON-LD availability, only this button. The other
    // .skladovost blocks on the page belong to carousel products, never to this one.
    const soldOut = [...document.querySelectorAll('#PDRight button')]
      .some((b) => /Produkt je vyprodaný/.test(b.textContent));
    return {
      name: p.name || txt(document, 'h1'),
      brand: p.brand?.name ?? null,
      code: p.sku ?? field('Kód'),
      pn: p.mpn ?? field('P/N'),
      price: p.offers?.price != null ? +p.offers.price : czk(box.querySelector('.product_dph')?.textContent),
      was: czk(box.querySelector('.product_oldprice')?.textContent),
      discount: txt(box, '.product_sale'),
      was_note: txt(box, '.product_sale_info'),  // "původní cena je nejnižší cena 30 dní před…"
      condition: (badges.find((b) => b?.startsWith('Stav zboží:')) || '').replace('Stav zboží:', '').trim() || null,
      warranty_months: +(field('Záruka') || '').replace(/\D/g, '') || null,
      ...(soldOut ? { stock: 'Produkt je vyprodaný - na dotaz', stock_qty: null, loaded: true } : stock(box)),
      sold_out: soldOut,
      ld_avail: p.offers?.availability?.split('/').pop() ?? null,
      badges,
      category: crumbs?.itemListElement?.map((c) => c.item?.name) ?? null,
      image: [].concat(p.image || [])[0] || null,
      url: p.offers?.url || location.href,
    };
  }

  return {
    page_url: location.href,
    total: czk(document.querySelector('#ItemCount')?.textContent),
    items: [...document.querySelectorAll('#productContainer div.item_b')].map((it) => {
      const a = it.querySelector('a.item_b_name');
      return {
        name: clean(a?.textContent),
        code: it.dataset.code,
        price: czk(it.querySelector('.item_b_cena')?.textContent),
        was: czk(it.querySelector('.item_s_cena .trought')?.textContent),
        ...stock(it.querySelector('.item-large-screen .skladovost')?.parentElement || it),
        url: a ? new URL(a.getAttribute('href'), location.origin).href : null,
      };
    }),
  };
}
