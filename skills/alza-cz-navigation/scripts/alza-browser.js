// In-browser alza.cz reader: the same fields as alza.py, for when the headless script
// is unavailable. Pass this whole function to the browser tool's "evaluate in page" call,
// with URLS filled in, while the selected tab is on www.alza.cz (fetch() from another
// site's tab fails with "Failed to fetch"). Product URLs (…-d<id>.htm) give one detail row;
// anything else is read as a listing (search, category, sort URL; append -pN for page N).
// Keep a call to about 10 URLs: it waits 1.5 s between fetches to avoid throttling.
async () => {
  const URLS = ['/nolari-smrk-natura-100-900-led-180-cm-d13682962.htm'];

  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim() || null;
  const czk = (s) => { const d = (s || '').split(',')[0].replace(/\D/g, ''); return d ? +d : null; };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function product(doc, html, url) {
    const ld = [...doc.querySelectorAll('script[type="application/ld+json"]')]
      .map((s) => { try { return JSON.parse(s.textContent); } catch { return {}; } })
      .find((d) => d['@type'] === 'Product');
    if (!ld) return { url, error: 'no Product JSON-LD: throttled (wait, retry) or not a product page' };
    const spec = Object.fromEntries((ld.offers.priceSpecification || [])
      .map((p) => [p.priceType.split('/').pop(), p.price]));
    // analytics push in the raw HTML: item_alza_stock false = ships from the supplier
    const dl = html.match(/\{[^{}]*"item_alza_stock"[^{}]*\}/);
    const item = dl ? JSON.parse(dl[0]) : {};
    const warranty = (doc.body.textContent.match(/Záruka (\d+) měsíc/) || [])[1];
    return {
      name: ld.name, brand: ld.brand?.name, code: ld.sku,
      price: spec.SalePrice ?? ld.offers.price, regular: spec.RegularPrice ?? null,
      avail: clean(doc.querySelector('.stcStock')?.textContent),  // the visible label; JSON-LD availability lies
      alza_stock: item.item_alza_stock ?? null,
      warranty_months: warranty ? +warranty : null,
      rating: ld.aggregateRating?.ratingValue ?? null, ratings: ld.aggregateRating?.ratingCount ?? null,
      image: [].concat(ld.image || []).map((i) => i.url || i)[0] || null,  // ImageObject[]
      url,
    };
  }

  function listing(doc, url) {
    return {
      page_url: url, total: czk(doc.querySelector('#lblNumberItem')?.textContent),
      items: [...doc.querySelectorAll('.browsingitem')].map((it) => {
        const a = it.querySelector('a.name');
        return {
          name: clean(a?.textContent), code: it.dataset.code,
          price: czk(it.querySelector('.js-price-box__primary-price__value')?.textContent),
          was: czk(it.querySelector('.ads-pb__original-price')?.textContent),
          avail: clean(it.querySelector('.avlVal')?.textContent),
          url: a ? new URL(a.getAttribute('href'), location.origin).href.split('?')[0] : null,
        };
      }),
    };
  }

  const out = [];
  for (const [i, u] of URLS.entries()) {
    if (i) await sleep(1500);
    const r = await fetch(u);
    const html = await r.text();
    const doc = new DOMParser().parseFromString(html, 'text/html');
    out.push(/-d\d+\.htm/.test(r.url) ? product(doc, html, r.url) : listing(doc, r.url));
  }
  return out;
}
