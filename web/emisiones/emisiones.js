// Emisiones por provincia (web/emisiones.html#p=<province code>): what the industrial and livestock complexes of the PRTR-España register release to air, four pollutants at once.
// Four small maps (one per pollutant, the same province marked in all), the five largest provinces under each map, the card of the chosen province, a fifth map with the number of
// farms (Daniel's choice of 22-12-2026, variant B) and a table that sorts by any column.
// Data: data/provincias.json (pipeline/build/provincias.py): province outlines and the figures of emisiones.json, all of them from 3 complexes or more. This page adds no figure of its own:
// the total is the sum of the provinces with a figure (the register's national figure is not published, see DATA_CONTRACTS.md "PRTR") and the shares are over that sum.
// #m=<INE code of a municipality> (the links of the sidebar) opens the province of that municipality.
// Pure parts (exported, no DOM): model, farmModel, fmt, fmtPc, pct, hashProvince. The page starts only where there is a document.
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dec = (n, d = 1) => { const [i, f] = Number(n).toFixed(d).split('.'); return grp(i) + (f ? ',' + f : ''); };
const list = (a) => (a.length > 1 ? a.slice(0, -1).join(', ') + ' y ' + a[a.length - 1] : a.join(''));

// ---- pure parts
export const KEYS = ['co2', 'ch4', 'nh3', 'nox'];
// Where each one comes from, share of the national total by sector of the register, measured on the files of 2024 (22-12-2026): CO2 energy 48 %; CH4 waste 52 % and farms 46 %;
// NH3 farms 94 %; NOx energy 48 %. A new year of data asks for a new measurement (tests/test_emisiones_page.py stops there).
const POLL = {
  co2: { h: 'CO<sub>2</sub>', n: 'CO2', from: 'Casi la mitad sale de las instalaciones de energía.' },
  ch4: { h: 'Metano', n: 'metano', from: 'Sale casi todo de los residuos y de las granjas.' },
  nh3: { h: 'Amoniaco', n: 'amoniaco', from: 'Sale casi todo de las granjas.' },
  nox: { h: 'Óxidos de nitrógeno', n: 'óxidos de nitrógeno', from: 'Casi la mitad sale de las instalaciones de energía.' },
};
export const fmt = (t) => (t >= 1e6 ? dec(t / 1e6, 1) + ' mill. t' : grp(t) + ' t');
export const fmtPc = (kg) => (kg >= 1000 ? dec(kg / 1000, 1) + ' t' : kg >= 10 ? grp(kg) + ' kg' : kg >= 1 ? dec(kg, 1) + ' kg' : kg >= 0.001 ? grp(kg * 1000) + ' g' : '< 1 g');
export const pct = (x) => (x > 0 && x < 0.05 ? '< 0,1' : dec(x, 1)) + ' %';
// Per pollutant: provinces with a figure from the largest, their sum, the place of each one and its colour group (1-5, five groups with the same number of provinces).
export function model(provinces) {
  const out = {};
  for (const k of KEYS) {
    const order = provinces.filter((p) => p.air && p.air[k] != null).sort((a, b) => b.air[k] - a.air[k] || a.code.localeCompare(b.code));
    const rank = {}, bin = {}, n = order.length;
    order.forEach((p, i) => { rank[p.code] = i + 1; bin[p.code] = 5 - Math.floor(i * 5 / n); });
    out[k] = { order, rank, bin, sum: order.reduce((s, p) => s + p.air[k], 0) };
  }
  return out;
}
// Year by year of one pollutant (field h of a province): a column per year, its height over the largest year, and the change from the first year with a figure to the last one.
export function yearly(h, years) {
  const top = Math.max(...h.map((v) => v || 0)), i = h.findIndex((v) => v != null), last = h[h.length - 1];
  return { cols: h.map((v, n) => ({ y: years[n], v, pc: v == null ? 0 : Math.max(2, 100 * v / top) })), from: i < 0 ? null : years[i], change: last == null || i < 0 || i === h.length - 1 ? null : 100 * (last / h[i] - 1) };
}
// Nitrogen or phosphorus released straight to the sea and to rivers, Spain: {c, t, edar, fish, rest: [sea, river]} -> total and the two splits, in %
export function waterModel(w) {
  const sum = (a) => a[0] + a[1], t = sum(w.edar) + sum(w.fish) + sum(w.rest), sea = w.edar[0] + w.fish[0] + w.rest[0];
  return { t: w.t, from: ['edar', 'fish', 'rest'].map((k) => [k, 100 * sum(w[k]) / t]), to: [['sea', 100 * sea / t], ['riv', 100 * (t - sea) / t]] };
}
export const signed = (x) => { const n = Math.round(x); return (n > 0 ? '+' : n < 0 ? '−' : '') + grp(Math.abs(n)) + ' %'; };
// Farms per province (field g: 0 or 3 or more; absent when they are 1 or 2): the same order, rank and colour groups; a province with none has no colour group.
export function farmModel(provinces) {
  const order = provinces.filter((p) => p.g > 0).sort((a, b) => b.g - a.g || a.code.localeCompare(b.code)), rank = {}, bin = {};
  order.forEach((p, i) => { rank[p.code] = i + 1; bin[p.code] = 5 - Math.floor(i * 5 / order.length); });
  return { order, rank, bin };
}
// Province named by the hash: #p=22, or the province of the municipality of #m=22125. Null when there is none.
export function hashProvince(hash, known) {
  const q = new URLSearchParams(String(hash).replace(/^#/, '')), p = q.get('p'), m = q.get('m');
  const c = p && /^\d{2}$/.test(p) ? p : m && /^\d{5}$/.test(m) ? m.slice(0, 2) : null;
  return c && known(c) ? c : null;
}

const DEF = '22'; // Huesca: high in methane and ammonia, low in CO2
let D, P, BY, M, F, sel = null, sort = 'co2', hov = null, touch = false, svgs = [], SH = null;
const share = (k, p) => 100 * p.air[k] / M[k].sum;
const why = (p) => (p.c == null ? 'Tiene menos de 3 complejos: no damos su cifra.' : `Sin cifra: en ${D.year} declararon ${grp(p.r)} de sus ${grp(p.c)} complejos, y menos de 3 dieron emisiones al aire.`);

// First paint without the data: the head of the page (tests/test_skeletons.py keeps it equal to the one in the HTML).
const head = () => '<a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-em">Qué echan al aire las industrias y las granjas</h1><p class="lede">Cuatro contaminantes, provincia a provincia. Pasa por un mapa y la misma provincia se marca en los demás.</p>';
function skeleton() {
  if ($('app').querySelector('.band')) return; // the HTML already carries it
  $('app').innerHTML = `<section class="band" aria-labelledby="h-em"><div class="wrap">${head()}</div></section>
<p class="wrap loading">Cargando las emisiones…</p>`;
}

const mapSVG = (bin, label) => `<svg class="em-map" viewBox="0 0 ${D.w} ${D.h}" role="img" aria-label="Mapa de España por provincias según ${label}">${P.map((p) => `<path d="${esc(p.d)}" data-c="${p.code}" class="q${bin[p.code] || 0}"/>`).join('')}<path class="hl" d=""/><path class="hs" d=""/></svg>`;
const ramp = () => `<p class="em-ramp">Menos<span aria-hidden="true">${[1, 2, 3, 4, 5].map((n) => `<i class="b${n}"></i>`).join('')}</span>Más</p>`;
const card = (k) => `<article class="em-card r-${k}" data-k="${k}"><h2><i aria-hidden="true"></i><span>${POLL[k].h}</span></h2><p class="em-from">${fmt(M[k].sum)} en las ${M[k].order.length} provincias con cifra. ${POLL[k].from}</p><div>${mapSVG(M[k].bin, `sus toneladas de ${esc(POLL[k].n)}. Las cifras están en la tabla.`)}${ramp()}</div><ol aria-label="Las cinco provincias con más ${esc(POLL[k].n)}"></ol><div class="tip" hidden></div></article>`;
const farmText = (p) => (p.c == null ? 'Tiene menos de 3 complejos.' : p.g == null ? 'Menos de 3 granjas.' : `${grp(p.g)} granjas de ${grp(p.c)} complejos`);
function farms() {
  const f = D.farms, few = P.filter((p) => p.c != null && p.g == null).map((p) => p.name), top = F.order[0].g;
  const kind = (t, n) => `<li><span>${t}</span><b>${grp(n)}</b><span class="track" aria-hidden="true"><i style="width:${Math.max(0.6, 100 * n / f.n).toFixed(1)}%"></i></span></li>`;
  return `<section class="em-far r-far" id="granjas" aria-labelledby="h-far">
<div class="em-k"><h2 id="h-far">${f.n > f.c / 2 ? 'Más de la mitad del registro son granjas' : 'Las granjas del registro'}</h2><p class="em-n"><b>${grp(f.n)}</b> de ${grp(f.c)} complejos</p><ul>${kind('De cerdos', f.pigs)}${kind('De aves', f.birds)}${kind('Piscifactorías', f.fish)}</ul>
<p>Solo están las grandes: más de 2.000 plazas para cerdos de cebo, 750 para cerdas o 40.000 para gallinas.${few.length ? ` En gris, con menos de 3 granjas: ${esc(list(few))}.` : ''}</p></div>
<div class="em-card" data-k="far"><div>${mapSVG(F.bin, 'su número de granjas. La cifra de cada una sale en su ficha y en la tabla.')}${ramp()}</div><div class="tip" hidden></div></div>
<div class="em-card" data-k="far"><h3>Dónde hay más</h3><ol aria-label="Las ocho provincias con más granjas">${F.order.slice(0, 8).map((p) => `<li><button type="button" data-c="${p.code}" aria-pressed="false"><span>${esc(p.name)}</span><b>${grp(p.g)}</b><span class="track" aria-hidden="true"><i style="width:${(100 * p.g / top).toFixed(1)}%"></i></span></button></li>`).join('')}</ol><div class="tip" hidden></div></div></section>`;
}
// Water (Daniel's choice of 22-12-2026, variant A: two bars). National only: by province one treatment plant would decide most of the figures (study of that day).
const WSUB = { n: 'Nitrógeno', p: 'Fósforo' }, WNAME = { edar: 'Depuradoras de ciudades', fish: 'Piscifactorías', rest: 'Industria y otros', sea: 'Al mar', riv: 'A los ríos' };
let wk = 'n';
function water() {
  const w = D.water[wk], m = waterModel(w);
  const bar = (h, l) => `<div><h3>${h}</h3><div class="em-wb" aria-hidden="true">${l.map(([k, x]) => `<i class="w-${k}" style="flex:${x.toFixed(2)}"></i>`).join('')}</div><ul class="em-wk">${l.map(([k, x]) => `<li><i class="w-${k}" aria-hidden="true"></i><span>${WNAME[k]}</span><b>${grp(x)} %</b></li>`).join('')}</ul></div>`;
  $('agua-in').innerHTML = `<p class="em-from">${grp(m.t)} t de ${WSUB[wk].toLowerCase()} en ${esc(D.year)}, de ${grp(w.c)} complejos. La mayor parte sale de las ciudades, ya depurada.</p><div class="em-w2">${bar('De dónde sale', m.from)}${bar('A dónde va', m.to)}</div>`;
  document.querySelectorAll('#agua [data-w]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.w === wk)));
}
const waterBox = () => `<section class="em-wa" id="agua" aria-labelledby="h-wa"><div class="em-wh"><h2 id="h-wa">Qué vierten al agua</h2><div class="em-seg" role="group" aria-label="Sustancia">${Object.keys(WSUB).map((k) => `<button type="button" data-w="${k}" aria-pressed="false">${WSUB[k]}</button>`).join('')}</div></div><div id="agua-in"></div>
<p class="em-wn">Solo el vertido directo al mar o a los ríos de los complejos del registro. No está el abono que llega de los campos de cultivo, ni las depuradoras de menos de 100.000 habitantes equivalentes.</p></section>`;
function notes() {
  const low = P.filter((p) => p.c != null && !KEYS.some((k) => p.air && p.air[k] != null)), few = P.filter((p) => p.c == null).map((p) => p.name);
  const a = ['Solo cuentan los complejos del registro PRTR: grandes industrias, centrales, vertederos y granjas grandes. No están el tráfico, las calefacciones ni las granjas pequeñas.',
    // measured on 2019-2024 (22-12-2026): most pig farms of Aragón still declare with fixed factors (8.5 t of ammonia the median one, 4.2 t in Cataluña); those that changed method declare x0.55 of ammonia and x2.7 of methane
    'Las granjas calculan su metano y su amoniaco con métodos distintos según la comunidad: compara con cuidado esas dos cifras entre provincias.',
    `De ${D.years[0]} a ${D.year} solo salen el CO2 y los óxidos de nitrógeno. Un salto grande suele ser una sola planta que abre, para o cierra.`,
    'Cada cifra suma 3 o más complejos. Por debajo de un umbral no hay obligación de declarar: sin cifra no significa cero.',
    ...low.map((p) => `${p.name} sale en gris: en ${D.year} declararon ${grp(p.r)} de sus ${grp(p.c)} complejos, y menos de 3 dieron emisiones al aire.`)];
  if (few.length) a.push(`${list(few)} ${few.length > 1 ? 'tienen' : 'tiene'} menos de 3 complejos: no damos su cifra.`);
  return `<ul class="em-notes">${a.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`;
}
function page() {
  $('app').innerHTML = `<section class="band" aria-labelledby="h-em"><div class="wrap">${head()}</div></section>
<section class="wrap em" id="mapas" aria-label="Mapas por contaminante"><div class="em-four">${KEYS.map(card).join('')}</div>
<div class="em-sel" id="fi" tabindex="-1"></div><p class="sh-sr" id="say" aria-live="polite"></p>${farms()}${waterBox()}${notes()}</section>
<section class="blk alt" id="provincias" aria-labelledby="h-tb"><div class="wrap"><div class="bh"><h2 id="h-tb">Todas las provincias, ${esc(D.year)}</h2></div><div class="em-tb" id="tb"></div></div></section>`;
  $('foot').innerHTML = `<h2>Fuentes</h2><ul>
<li><b>Emisiones</b>: ${esc(D.meta.attribution)} <a href="https://prtr-es.miteco.gob.es/informes/descargas.aspx" target="_blank" rel="noopener">PRTR-España</a></li>
<li><b>Años anteriores</b>: los ficheros del registro desde ${D.years[0]}, con los complejos que siguen en él. Falta el año en que declararon menos de 3.</li>
<li><b>Totales y porcentajes</b>: sobre la suma de las ${M.co2.order.length} provincias con cifra, no sobre todas las emisiones de España.</li>
<li><b>Por habitante</b>: población del INE a 1 de enero de 2026.</li>
<li><b>Granjas</b>: complejos del sector 7 del registro (cría intensiva de cerdos y aves, y acuicultura). Los tamaños mínimos son los del Real Decreto 508/2007.</li>
<li><b>Agua</b>: nitrógeno y fósforo totales. No se cuenta lo que un complejo manda a una depuradora o al alcantarillado, para no sumarlo dos veces.</li>
<li><b>Colores</b>: cinco grupos con casi el mismo número de provincias, hechos aparte para cada contaminante.</li>
<li><b>Mapa</b>: límites municipales de Eurostat GISCO, © EuroGeographics (uso no comercial), unidos por provincia.</li></ul><p>Elaboración propia a partir de datos oficiales; el Ministerio no respalda esta página.</p>`;
  $('fuentes').hidden = false;
}
// Written once: a choice only changes aria-pressed, so the keyboard focus stays where it was.
function tops() {
  for (const k of KEYS) {
    const o = M[k].order;
    document.querySelector(`.em-card[data-k="${k}"] ol`).innerHTML = o.slice(0, 5).map((p) => `<li><button type="button" data-c="${p.code}" aria-pressed="false"><span>${esc(p.name)}</span><b>${pct(share(k, p))}</b><span class="track" aria-hidden="true"><i style="width:${(100 * p.air[k] / o[0].air[k]).toFixed(1)}%"></i></span></button></li>`).join('');
  }
}
// Only CO2 and NOx (field h): methane and ammonia come from farms, which changed the way they work them out (see notes and sources/prtr.py HISTORY).
function past(p, k) {
  if (!p.h || !p.h[k]) return '<div class="em-ev"><span>Sin evolución: las granjas han cambiado su forma de calcularlo.</span></div>';
  const e = yearly(p.h[k], D.years);
  return `<div class="em-ev">${e.change == null ? '' : `<span><strong>${signed(e.change)}</strong> desde ${e.from}</span>`}<ol class="em-yr" aria-label="${esc(POLL[k].n)}, año a año">${e.cols.map((c) => { const t = c.v == null ? 'sin cifra' : fmt(c.v); return `<li${c.v == null ? ' class="no"' : ''}><span class="sh-sr">${c.y}: ${t}</span><b aria-hidden="true">${t}</b><i style="height:${c.pc.toFixed(1)}%"></i><small aria-hidden="true">${c.y}</small></li>`; }).join('')}</ol></div>`;
}
function summary() {
  const p = BY[sel], any = p.air && KEYS.some((k) => p.air[k] != null);
  $('fi').innerHTML = `<div class="em-hd"><h2>${esc(p.name)}</h2>${p.c == null ? '' : `<span>${grp(p.c)} complejos en el registro${p.g > 0 ? `, ${grp(p.g)} de ellos granjas` : ''}${p.r == null ? '' : `; ${grp(p.r)} declararon en ${esc(D.year)}`}</span>`}</div>`
    + (any ? `<div class="em-g">${KEYS.map((k) => `<div class="r-${k}"><span>${POLL[k].h}</span>${p.air[k] == null ? '<b>Sin cifra</b>' : `<b>${fmt(p.air[k])}</b><span>Puesto ${M[k].rank[sel]} de ${M[k].order.length} · ${pct(share(k, p))} de la suma</span><span>${fmtPc(1000 * p.air[k] / p.population)} por habitante</span>${past(p, k)}`}</div>`).join('')}</div>` : `<p class="em-no">${esc(why(p))}</p>`);
}
function table() {
  const name = (a, b) => a.name.localeCompare(b.name, 'es'), order = sort === 'g' ? F.order : sort === 'n' ? [...P].sort(name) : M[sort].order;
  const rows = order.concat(P.filter((p) => !order.includes(p)).sort(name));
  $('tb').innerHTML = `<table><thead><tr><th scope="col"${sort === 'n' ? ' aria-sort="ascending"' : ''}><button type="button" data-s="n">Provincia</button></th>${KEYS.map((k) => `<th scope="col"${sort === k ? ' aria-sort="descending"' : ''}><button type="button" data-s="${k}">${POLL[k].h}</button></th>`).join('')}<th scope="col" class="g"${sort === 'g' ? ' aria-sort="descending"' : ''}><button type="button" data-s="g">Granjas</button></th></tr></thead><tbody>${rows.map((p) => `<tr data-c="${p.code}"${p.code === sel ? ' class="on"' : ''}><td><button type="button">${esc(p.name).replace('/', '/<wbr>')}</button></td>${KEYS.map((k) => `<td class="r-${k}">${p.air && p.air[k] != null ? `${fmt(p.air[k])}<i class="b${M[k].bin[p.code]}" aria-hidden="true"></i>` : '<span class="muted">sin cifra</span>'}</td>`).join('')}<td class="g">${p.g == null ? `<span class="muted">${p.c == null ? 'sin cifra' : 'menos de 3'}</span>` : grp(p.g)}</td></tr>`).join('')}</tbody></table>`;
}
const mark = (svg, c, which) => svg.querySelector('.' + which).setAttribute('d', c ? BY[c].d : '');
function choose(c, push) {
  if (!BY[c]) return;
  sel = c; svgs.forEach((s) => mark(s, c, 'hs')); summary(); $('say').textContent = BY[c].name + ', provincia elegida';
  document.querySelectorAll('.em-card ol button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.c === c)));
  document.querySelectorAll('#tb tbody tr').forEach((r) => r.classList.toggle('on', r.dataset.c === c));
  if (push) { try { if (location.hash !== '#p=' + c) history.pushState(null, '', '#p=' + c); } catch (_) { /* file:// or blocked: the choice stays in memory */ } }
}
function hover(c) { if (c !== hov) { hov = c; svgs.forEach((s) => mark(s, c, 'hl')); } }
function tip(box, k, ev, c) {
  const t = box.querySelector('.tip');
  if (!c) { t.hidden = true; return; }
  const p = BY[c]; t.innerHTML = `<b>${esc(p.name)}</b><span>${k === 'far' ? farmText(p) : p.air && p.air[k] != null ? `${fmt(p.air[k])} · puesto ${M[k].rank[c]}` : esc(why(p))}</span>`; t.hidden = false;
  const r = box.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
  t.style.left = Math.max(4, Math.min(r.width - t.offsetWidth - 4, x + 14)) + 'px'; t.style.top = Math.max(4, y - t.offsetHeight - 12) + 'px';
}
const codeOf = (ev) => { const e = ev.target.closest('[data-c]'); return e ? e.dataset.c : null; };
const smooth = () => (matchMedia('(prefers-reduced-motion:reduce)').matches ? 'instant' : 'smooth');
// From the table or the search: to the card, with the focus, so the keyboard goes on from there.
function toCard() { const f = $('fi'); f.focus({ preventScroll: true }); f.scrollIntoView({ behavior: smooth(), block: 'center' }); }
function wire() {
  const boxes = [...document.querySelectorAll('.em-card')]; svgs = boxes.map((b) => b.querySelector('svg')).filter(Boolean);
  addEventListener('pointerdown', (e) => { touch = e.pointerType !== 'mouse'; if (touch) boxes.forEach((b) => tip(b)); });
  boxes.forEach((b) => {
    const k = b.dataset.k, onMap = (e) => (e.target.closest('svg') ? codeOf(e) : null);
    b.addEventListener('click', (e) => { const c = codeOf(e); if (!c) return; choose(c, true); if (touch && onMap(e)) tip(b, k, e, c); });
    b.addEventListener('pointermove', (e) => { if (e.pointerType !== 'mouse') return; const c = onMap(e); hover(c); tip(b, k, e, c); });
    b.addEventListener('pointerleave', (e) => { if (e.pointerType !== 'mouse') return; hover(null); tip(b); });
  });
  $('fi').addEventListener('pointerdown', (e) => { // a finger has no hover: a tap on a column shows its figure
    const li = e.pointerType !== 'mouse' && e.target.closest('.em-yr li'); document.querySelectorAll('.em-yr .at').forEach((x) => x.classList.remove('at')); if (li) li.classList.add('at');
  });
  $('agua').addEventListener('click', (e) => { const b = e.target.closest('[data-w]'); if (b) { wk = b.dataset.w; water(); } });
  $('tb').addEventListener('click', (e) => {
    const s = e.target.closest('[data-s]');
    if (s) { sort = s.dataset.s; table(); $('tb').querySelector(`[data-s="${sort}"]`).focus(); return; }
    const c = codeOf(e); if (c) { choose(c, true); toCard(); }
  });
  const nav = () => { const c = hashProvince(location.hash, (x) => BY[x]) || (location.hash ? null : DEF); if (c && c !== sel) choose(c); };
  addEventListener('popstate', nav); addEventListener('hashchange', nav);
}

const afterPaint = () => new Promise((ok) => (document.hidden ? ok() : requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(ok, 0))))); // a background tab paints nothing: do not wait there
async function start() {
  skeleton();
  await afterPaint();
  try { D = await getJSON('../data/provincias.json'); } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar las emisiones (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    P = D.provinces; BY = Object.fromEntries(P.map((p) => [p.code, p])); M = model(P); F = farmModel(P);
    page(); tops(); water(); wire(); table(); choose(hashProvince(location.hash, (c) => BY[c]) || DEF);
    const at = /^#(mapas|granjas|agua|provincias|fuentes)$/.exec(location.hash); if (at) $(at[1]).scrollIntoView({ behavior: 'instant' }); // the target did not exist when the browser read the address
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la página de emisiones (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try { // the sidebar search picks the province of the municipality
    SH = (await import('../shell/shell.js?v=1')).shell;
    const m = new URLSearchParams(location.hash.replace(/^#/, '')).get('m'); if (m && /^\d{5}$/.test(m)) SH.setMunicipality(m); // keeps the municipality in the sidebar links
    SH.onPick((code) => { choose(String(code).slice(0, 2), true); SH.setMunicipality(code); toCard(); });
  } catch (_) { /* without the sidebar the page still works */ }
}
if (typeof document !== 'undefined') {
  start();
  document.querySelector('.tnav')?.addEventListener('click', (e) => {
    const a = e.target.closest('a[href^="#"]'), t = a && $(a.getAttribute('href').slice(1));
    if (!t) return;
    e.preventDefault(); // scrolls and moves the focus WITHOUT touching location.hash: it holds the province (tests/test_tnav_hash.py)
    t.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'instant' : 'smooth' });
    t.setAttribute('tabindex', '-1'); t.focus({ preventScroll: true });
});
}
