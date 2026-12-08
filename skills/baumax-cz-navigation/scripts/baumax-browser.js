// In-browser baumax.cz reader for what the headless script cannot get: stock per store.
// Navigate the tab to a product page (/vrobek/…,<id>.html), decline the cookie dialog, then
// pass this whole function to the browser tool's "evaluate in page" call.
// It asks the site's own store-stock endpoint, the one the "Zkontrolovat" link calls, for
// each store whose name matches STORES, one request a second, and returns the detail with
// one stock line per store. Edit STORES before running: /Praha/ is the three Prague stores,
// /./ is all 23 (about 25 s).
async () => {
  const STORES = /Praha/;

  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim() || null;
  const num = (s) => { const m = (s || '').replace(/ /g, ' ').match(/\d[\d ]*(?:[.,]\d+)?/); return m ? +m[0].replace(/ /g, '').replace(',', '.') : null; };
  const txt = (sel, root = document) => clean(root.querySelector(sel)?.textContent);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  if (!/\/vrobek\//.test(location.pathname)) return { error: 'not a product page (/vrobek/…)', url: location.href };
  const field = (label) => {
    const p = [...document.querySelectorAll('.zakladka-opis .dane p')].find((x) => (txt('.label', x) || '').startsWith(label));
    return p ? txt('.value', p) : null;
  };
  const box = document.querySelector('.produkt-prawa') || document;
  const detail = {
    name: txt('h1.tytul'),
    code: field('Kód'),
    price: num(txt('.js-cena', box)),
    package_price: num(txt('.js-cena-bazowa', box)),
    regular: num(txt('.cena_katalogowa .stara-cena', box)),
    prior: num(txt('.jq-historical', box)),
    availability: field('Dostupnost'),
    delivery: field('Předpokládaná lhůta dodání'),
    url: location.href,
  };

  const rows = [...document.querySelectorAll('.dostepnosc-w-sklepie-sklep')];
  if (!rows.length) return { ...detail, stock: null, note: 'no store list on this page: e-shop only (e.g. "zboží na objednávku")' };
  if (typeof ajaxLinks === 'undefined' || !ajaxLinks.sprawdzDostepnosc) return { ...detail, stock: null, note: 'ajaxLinks.sprawdzDostepnosc missing: page not fully loaded, or the site changed' };

  const stock = [];
  for (const row of rows) {
    const a = row.querySelector('a.sprawdz_dostepnosc');
    const name = txt('.dostepnosc-w-sklepie-nazwa', row);
    const address = txt('.dostepnosc-w-sklepie-adres', row);
    if (!a || !STORES.test(`${name} ${address}`)) continue;
    if (stock.length) await sleep(1000);
    // window.fetch is wrapped by the site: it adds the X-CSRF-Token header for /ajax/ URLs.
    const body = new URLSearchParams({ id_sklepu: a.dataset.idSklepu, id_magazynu: a.dataset.idMagazynu, kod_produktu: a.dataset.kodProduktu });
    try {
      const r = await fetch(ajaxLinks.sprawdzDostepnosc, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest' },
        body,
      });
      const j = await r.json();
      // The page shows only "k dispozici" (zapas > 0) or "nedostupný"; a positive `limit` blanks the box.
      stock.push({ store: j.sklep?.nazwa || name, address, qty: j.zapas != null ? +j.zapas : null,
                   available: j.zapas != null ? +j.zapas > 0 : null, limit: j.limit ?? null, error: j.error || null });
    } catch (e) {
      stock.push({ store: name, address, qty: null, available: null, error: String(e) });
    }
  }
  return { ...detail, stock };
}
