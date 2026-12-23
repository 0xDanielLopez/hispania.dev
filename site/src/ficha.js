// Text of the page of one municipality (hispania.dev/municipio/<name>) for a reader that does not run its script: title, description, JSON-LD and the table of
// figures. Everything comes from data/ficha/<province>.json, the file the card itself starts from (pipeline/build/ficha.py). No DOM and no Workers API here, so
// the tests run it with node (tests/test_direcciones.py).
import { DIR } from '../../web/simple/direcciones.js';
import { NAMES } from './nombres.js';

export const BASE = 'https://hispania.dev';
const NF0 = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0, useGrouping: 'always' });
const NF1 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' });
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const LEFT_OUT = new Set(['mayor_pay']); // the pay of one person: only in the card, with its context
export const NO_PROVINCE = new Set(['crime_rate', 'rent_change']); // too few municipalities with a figure for a mean of the province: the card leaves it out too (isPartial of simple.js)

// the same rules as fmt() of web/simple/simple.js
export function fmt(v, ind) {
  if (v == null || Number.isNaN(v)) return 'sin dato';
  let s = ind.format === 'eur' ? NF0.format(v) + ' €' : ind.format === 'years' ? NF1.format(v) + ' años' : ind.format === 'pct' ? NF1.format(v) + ' %' : ind.format === 'int' ? NF0.format(v) : NF1.format(v);
  if ((ind.key === 'growth' || ind.key === 'interior_balance') && v > 0) s = '+' + s;
  if (ind.key === 'density') s += ' hab./km²';
  if (ind.key === 'household') s += ' personas';
  return s;
}

export function pageOf(code, shard) {
  const row = shard.rows.find((r) => r[0] === code); if (!row) return null;
  const col = Object.fromEntries(shard.cols.map((c, i) => [c, i])), by = Object.fromEntries(shard.indicators.map((i) => [i.key, i]));
  const name = row[col.name], prov = shard.province, url = `${BASE}/municipio/${DIR[code]}`;
  const has = (k) => by[k] && row[col[k]] != null, val = (k) => fmt(row[col[k]], by[k]);
  const facts = [row[col.population] != null ? `${NF0.format(row[col.population])} habitantes` : '', has('income') ? `renta neta media de ${val('income')} por persona` : '',
    has('age_mean') ? `edad media de ${val('age_mean')}` : '', has('unemployment') ? `paro registrado del ${val('unemployment')}` : ''].filter(Boolean);
  const list = facts.length > 1 ? facts.slice(0, -1).join(', ') + ' y ' + facts[facts.length - 1] : facts.join('');
  const title = `${name}: población, renta, paro y más datos`;
  const description = `${name}, en la provincia de ${prov.name}: ${list}. Compáralo con su provincia y con otros municipios.`;
  const rows = shard.indicators.filter((i) => !LEFT_OUT.has(i.key) && row[col[i.key]] != null).map((i) => `<tr><th scope="row">${esc(i.label)} <small>(${esc(i.unit)}, ${i.key === 'growth' ? '2021 a 2026' : esc(i.year)})</small></th><td>${esc(fmt(row[col[i.key]], i))}</td>`
    + `<td>${NO_PROVINCE.has(i.key) ? 'sin dato' : esc(fmt(prov.values[i.key], i)) + (i.aggregate === 'median' ? ' (mediana)' : '')}</td><td>${esc(i.source)}</td></tr>`).join('');
  const others = Object.entries(DIR).filter(([c]) => c !== code);
  const html = `<h1>${esc(name)}</h1><p>${esc(description)}</p><table><caption>${esc(name)} y su provincia en cifras</caption><thead><tr><th scope="col">Dato</th><th scope="col">${esc(name)}</th>`
    + `<th scope="col">Provincia de ${esc(prov.name)}</th><th scope="col">Fuente</th></tr></thead><tbody>${rows}</tbody></table><p>La ficha completa, con su evolución y sus servicios, necesita JavaScript.</p>`
    + `<h2>Otras fichas</h2><ul>${others.map(([c, s]) => `<li><a href="/municipio/${s}">${esc(NAMES[c])}</a></li>`).join('')}</ul>`;
  const ld = { '@context': 'https://schema.org', '@graph': [{ '@type': 'WebPage', '@id': url + '#webpage', url, name: title, description, inLanguage: 'es',
    isPartOf: { '@type': 'WebSite', '@id': BASE + '/#website', name: 'hispania.dev', url: BASE + '/' },
    about: { '@type': 'City', name, identifier: { '@type': 'PropertyValue', propertyID: 'INE', value: code }, containedInPlace: { '@type': 'AdministrativeArea', name: `Provincia de ${prov.name}` } } }] };
  return { url, title: title + ' | hispania.dev', description, html, ld: JSON.stringify(ld).replace(/<\//g, '<\\/') };
}
