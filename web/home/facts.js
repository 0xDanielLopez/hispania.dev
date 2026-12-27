// Municipality fact blocks (plants, hospitals, payment period, debt, budget, IBI, vehicles, rent, municipal elections) shared by the front-page panel (home.js) and the full page (simple.js).
// Pure renderers: they take the loaded file and return HTML; each caller owns its loading and its state.
const NF0 = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0, useGrouping: 'always' });
const NF1 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' });
const NF2 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: 'always' });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const isNum = (v) => v != null && !Number.isNaN(v);
export const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
export const monthLabel = (m) => { const a = /^(\d{4})-(\d{2})$/.exec(m || ''); return a ? MESES[+a[2] - 1] + ' de ' + a[1] : String(m || ''); };
export const trEur = (v) => (isNum(v) ? (v >= 1e6 ? NF1.format(v / 1e6) + ' M€' : NF0.format(v) + ' €') : 'Sin dato');
const elDot = (c) => `<i class="el-dot" style="background:${esc(c)}"></i>`;
// file name -> data/<file>.json
export const FACT_FILES = { nuclear: 'nucleares', hosp: 'hospitales', pmp: 'pmp', deuda: 'deuda_viva', conprel: 'conprel', ibi: 'ibi', veh: 'vehiculos', alq: 'alquiler', edar: 'depuradoras_municipios', prtr: 'emisiones', elec: 'elecciones' };

export function nuclearHTML(d, code) {
  const n = d.near && d.near[code], it = n && d.items[n[1]];
  if (!it) return '';
  const nm = it.name.replace(/^Central nuclear (de |José )?/, (m, a) => (a === 'José ' ? 'José ' : '')), off = it.estado === 'en funcionamiento' ? '' : ` (${it.estado})`;
  const txt = n[0] === 0 ? `Tiene la central nuclear de ${esc(nm)}${esc(off)}` : `Central nuclear de ${esc(nm)}${esc(off)} a ${esc(NF0.format(Math.round(n[0])))} km`;
  return `<p class="cap m-extra m-nuc">☢️ ${txt}</p>`;
}

export function hospHTML(d, code) {
  const n = d.nearest && d.nearest[code], items = d.items || [];
  if (!n || !items[n[1]]) return '';
  const h = items[n[1]];
  const txt = n[0] === 0 ? `Tiene hospital general: ${esc(h.n)}` : `Hospital general más cercano: ${esc(h.n)}, a ${esc(NF1.format(n[0]))} km (línea recta)`;
  return `<p class="cap m-extra m-hosp">🏥 ${txt}</p>`;
}

function pmpLast(s) { for (let i = s.length - 1; i >= 0; i--) if (isNum(s[i])) return i; return -1; }
function pmpSpark(s, bad) {
  const a = s.slice(-12), W = 96, H = 22, vs = a.filter(isNum); if (vs.length < 2) return '';
  const lo = Math.min(0, ...vs), hi = Math.max(30, ...vs) * 1.05, X = (i) => 2 + i * (W - 4) / (a.length - 1), Y = (v) => H - 2 - (v - lo) / (hi - lo) * (H - 4);
  let d = '', pen = false; a.forEach((v, i) => { if (isNum(v)) { d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true; } else pen = false; });
  const li = a.length - 1 - [...a].reverse().findIndex(isNum);
  return `<svg class="pm-sp${bad ? ' bad' : ''}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Últimos 12 meses, en días; la línea de puntos es el plazo legal de 30"><line x1="0" x2="${W}" y1="${Y(30).toFixed(1)}" y2="${Y(30).toFixed(1)}"/><path d="${d}"/><circle cx="${X(li).toFixed(1)}" cy="${Y(a[li]).toFixed(1)}" r="2"/></svg>`;
}

export function pmpHTML(d, code) {
  const o = d.ayuntamientos && d.ayuntamientos[code]; if (!o || !o.s) return '';
  const i = pmpLast(o.s); if (i < 0) return '';
  const v = o.s[i], lim = (d.meta && d.meta.legal_limit_days) || 30, bad = v > lim, mes = monthLabel(d.months[i]);
  return `<p class="cap m-extra m-pmp">🧾 Paga a sus proveedores en <b>${esc(NF1.format(v))} días</b> (${esc(mes)}; plazo legal ${esc(lim)})${bad ? ' <span class="pm-badge">Por encima del plazo</span>' : ''}${pmpSpark(o.s.slice(0, i + 1), bad)}</p>`;
}

function dvSpark(s, y0) {
  const W = 96, H = 22, vs = s.filter(isNum); if (vs.length < 2 || Math.max(...vs) <= 0) return '';
  const hi = Math.max(...vs) * 1.05, X = (i) => 2 + i * (W - 4) / (s.length - 1), Y = (v) => H - 2 - v / hi * (H - 4);
  let d = '', pen = false; s.forEach((v, i) => { if (isNum(v)) { d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true; } else pen = false; });
  const li = s.length - 1 - [...s].reverse().findIndex(isNum);
  return `<svg class="pm-sp" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Deuda viva de ${esc(y0)} a ${esc(y0 + s.length - 1)}"><path d="${d}"/><circle cx="${X(li).toFixed(1)}" cy="${Y(s[li]).toFixed(1)}" r="2"/></svg>`;
}

export const dvDate = (y) => '31-12-' + y;

export function dvHTML(d, code) {
  const o = d.ayuntamientos && d.ayuntamientos[code]; if (!o || !o.s) return '';
  const n = o.s.length - 1, v = o.s[n], when = dvDate(d.years[n]);
  const txt = !isNum(v) ? '<b>sin dato</b>' : v === 0 ? '<b>Sin deuda</b>' : isNum(o.pc) ? `<b>${esc(NF0.format(Math.round(o.pc)))} € por habitante</b>` : `<b>${esc(trEur(v))}</b>`;
  return `<p class="cap m-extra m-deuda">💶 Deuda viva: ${txt} (${esc(when)})${dvSpark(o.s, d.years[0])}</p>`;
}

export function cpHTML(d, code) {
  const o = d.ayuntamientos && d.ayuntamientos[code]; if (!o) return '';
  const txt = !isNum(o.g) ? '<b>sin dato</b>' : isNum(o.gp) ? `Gastó <b>${esc(NF0.format(Math.round(o.gp)))} € por habitante</b>${isNum(o.ex) ? ' (' + esc(NF0.format(Math.round(o.ex))) + ' % de lo presupuestado)' : ''}` : `Gastó <b>${esc(trEur(o.g))}</b>${isNum(o.ex) ? ' (' + esc(NF0.format(Math.round(o.ex))) + ' % de lo presupuestado)' : ''}`;
  return `<p class="cap m-extra m-presup">📊 Presupuesto ${esc(d.year)}: ${txt}</p>`;
}

// IBI urbano (Catastro): rate and mean receipt of the latest year; the País Vasco and Navarra provinces are not in the file (foral tax offices)
const NF3 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 0, maximumFractionDigits: 3 });
const IBI_FORAL = new Set(['01', '20', '48', '31']);
export function ibiHTML(d, code) {
  const o = d.ayuntamientos && d.ayuntamientos[code];
  if (o && isNum(o.t)) {
    const nat = d.nation && isNum(d.nation.mean) ? ` (media sin País Vasco ni Navarra: ${esc(NF0.format(d.nation.mean))} €)` : '';
    const mean = isNum(o.m) ? `, recibo medio <b>${esc(NF0.format(o.m))} €</b>${nat}` : ' (sin recibos urbanos ese año)'; // a town hall with a rate and 0 receipts (Requejo 2025)
    return `<p class="cap m-extra m-ibi">🏠 IBI urbano ${esc(d.year)}: tipo <b>${esc(NF3.format(o.t))} %</b>${mean}</p>`;
  }
  if (!o && IBI_FORAL.has(String(code).slice(0, 2))) return '<p class="cap m-extra m-ibi">🏠 IBI urbano: lo gestiona la hacienda foral (sin dato del Catastro)</p>';
  return '';
}

// Vehicles domiciled in the municipality (DGT): cars, per 1,000 people against Spain, mean age of the cars, electrified vehicles.
// A vehicle counts where it is domiciled: above meta.fleet_note_per_1000 the line says so (rental and company fleets)
export function vehHTML(d, code) {
  const o = d.municipios && d.municipios[code]; if (!o) return '';
  const n = d.nation || {}, m = d.meta || {};
  const nat = isNum(n.k) ? ` (España: ${esc(NF0.format(n.k))})` : '';
  const age = isNum(o.a) ? `, antigüedad media <b>${esc(NF1.format(o.a))} años</b>` : '';
  const el = isNum(o.e) ? `; ${esc(NF0.format(o.e))} vehículos electrificados` : '';
  const fleet = isNum(m.fleet_note_per_1000) && o.k > m.fleet_note_per_1000 ? '. Cuenta dónde está domiciliado cada vehículo, también los de empresas, no dónde circula' : '';
  return `<p class="cap m-extra m-veh">🚗 Vehículos domiciliados ${esc(d.year)}: <b>${esc(NF0.format(o.c))} turismos</b>, ${esc(NF0.format(o.k))} por 1.000 habitantes${nat}${age}${el}${fleet}</p>`;
}

// Rent of main homes (SERPAVI, Ministerio de Vivienda): flats per m2 against the median of the province, the whole flat, houses per m2.
// Rents declared in force that year (tax returns), not asking prices; a level in euros, not the INE index of the rise (rent_change)
export function alqHTML(d, code) {
  const o = d.municipios && d.municipios[code]; if (!o) return '';
  const pv = d.provincias && d.provincias[String(code).slice(0, 2)], parts = [];
  if (isNum(o.m)) {
    const why = [isNum(o.n) ? `${esc(NF0.format(o.n))} pisos alquilados` : '', pv && isNum(pv.m) ? `provincia: ${esc(NF2.format(pv.m))} €/m²` : ''].filter(Boolean);
    const whole = isNum(o.r) ? `, <b>${esc(NF0.format(o.r))} €</b> al mes el piso entero` : '';
    parts.push(`pisos <b>${esc(NF2.format(o.m))} €/m² al mes</b>${why.length ? ` (${why.join('; ')})` : ''}${whole}`);
  }
  if (isNum(o.u)) parts.push(`casas <b>${esc(NF2.format(o.u))} €/m²${isNum(o.m) ? '' : ' al mes'}</b>`);
  if (!parts.length) return '';
  return `<p class="cap m-extra m-alq">🏘️ Alquiler mediano de vivienda habitual ${esc(d.year)}: ${parts.join('; ')}. Según la declaración de la renta: no son precios de anuncios</p>`;
}

// Urban waste water treatment plants that serve the municipality (MITECO, questionnaire 2023): how many, treatment, declared performance (Daniel's choice of
// 22-12-2026, variant A: one sentence). The words are those of the map layer (home.js edar card). No plant to its name = no line: a neighbour's may serve it
// `u`: an official text of 2025 or 2026 says that its plant is not running yet: before, in bold, after, credit
// `n`: the names of the plants, when some are a neighbour's (Cataluña); `p`: they serve other settlements of the municipality, not its town
const EDAR_T = ['primario', 'secundario', 'más riguroso (elimina nitrógeno o fósforo)'];
export function edarHTML(d, code) {
  const o = d.municipios && d.municipios[code]; if (!o) return '';
  const list = (a) => esc(a.join(', ')).replace(/, (?=[^,]*$)/, /^h?i(?!e)/i.test(a[a.length - 1]) ? ' e ' : ' y ');
  if (o.s) return `<p class="cap m-extra m-edar">🚰 Aguas residuales: declaró en ${esc(d.year)} <b>no tener depuradora</b>${o.s.length ? ` en ${list(o.s)}` : ''}; desde entonces puede haber entrado una en servicio</p>`;
  if (o.u) return `<p class="cap m-extra m-edar">🚰 Aguas residuales: ${esc(o.u[0])} <b>${esc(o.u[1])}</b> ${esc(o.u[2])}; desde entonces puede haber cambiado</p>`;
  const n = o.t[0] + o.t[1] + o.t[2], b = o.b || 0, x = o.x || 0, all = n === 2 ? 'las dos' : 'todas';
  const kinds = [2, 1, 0].filter((k) => o.t[k]).map((k) => [o.t[k], EDAR_T[k]]);
  const who = (o.n ? ` (${list(o.n)})` : '') + (o.p ? ' para una parte del municipio' : '');
  const tr = kinds.length === 1 ? `${n === 1 ? (o.p ? ',' : '') : `, ${all}`} con tratamiento ${kinds[0][1]}` : `, ${kinds.map(([q, t]) => `${q} con tratamiento ${t}`).join(' y ').replace(/ y (?=.* y )/, ', ')}`;
  const perf = x === n ? 'rendimiento sin dato' : `rendimiento declarado ${b === n ? `<b>insuficiente</b>${n === 1 ? '' : ` en ${all}`}`
    : b ? `<b>insuficiente en ${b}</b> (${esc((o.w || []).join(', '))})` : `<b>correcto</b>${n === 1 ? '' : x ? ` en ${n - x}` : ` en ${all}`}`}${x ? `; ${x} sin dato` : ''}`;
  return `<p class="cap m-extra m-edar">🚰 Aguas residuales, fin de ${esc(d.at)}: <b>${esc(NF0.format(n))} ${n === 1 ? 'depuradora' : 'depuradoras'}</b>${who}${tr}; ${perf}${o.v ? `. En ${list(o.v)} declaró <b>no tener</b>; desde entonces puede haber entrado una en servicio` : ''}</p>`;
}

// Industrial and livestock complexes of the PRTR-España register (MITECO): how many, how many reported, CO2 to air, and the province.
// A municipality with 1 or 2 complexes has no figures of its own (they go with its province: many are farms of one person); every
// figure of emisiones.json comes from 3 complexes or more (pipeline/build/emisiones.py). The link opens the page of the provinces at the province of the
// municipality (Daniel's choice of 22-12-2026, variant B: on its own line, under the text)
export function prtrHTML(d, code) {
  const o = d.municipios && d.municipios[code], few = !o && (d.pocos || []).includes(String(code));
  if (!o && !few) return '';
  const pv = d.provincias && d.provincias[String(code).slice(0, 2)];
  const prov = pv && isNum(pv.c) ? `${esc(NF0.format(pv.c))} complejos${pv.air && isNum(pv.air.co2) ? `, ${esc(NF0.format(pv.air.co2))} t de CO2` : ''}` : '';
  const link = prov ? `<a class="m-lk" href="emisiones.html#m=${esc(code)}">Ver la provincia en los mapas de emisiones ›</a>` : '';
  const head = `🏭 Industria y granjas del registro de emisiones (PRTR) ${esc(d.year)}: `;
  if (few) return `<p class="cap m-extra m-prtr">${head}1 o 2 complejos. Con menos de 3 no damos sus cifras${prov ? `: van en el total de la provincia (${prov})` : ''}${link}</p>`; // no province block: Ceuta, Melilla
  const co2 = o.air && isNum(o.air.co2) ? `, <b>${esc(NF0.format(o.air.co2))} t de CO2</b> al aire al año` : '';
  return `<p class="cap m-extra m-prtr">${head}<b>${esc(NF0.format(o.c))} complejos</b> (${esc(NF0.format(o.r))} notificaron)${co2}${prov ? `. Provincia: ${prov}` : ''}${link}</p>`;
}

// y = the municipal election year to show ('2023' or '2019')
export function muniElecHTML(d, code, y) {
  const E = d, ms = E.munis[code] || {}, e = ms[y], other = y === '2023' ? '2019' : '2023';
  const tg = ms[other] ? `<button type="button" class="el-tg" data-eym="${other}">${other === '2019' ? 'Ver 2019' : 'Ver 2023'}</button>` : '';
  if (!e) return `<div class="m-el"><p class="cap m-extra">🗳️ Municipales ${y}: sin datos en el fichero de Interior.</p>${tg}</div>`;
  const w = e.win && E.parties[e.win], wl = e.lists.find((l) => l[0] === e.win);
  let t = `🗳️ Municipales ${y}: `;
  t += w ? `lista más votada ${elDot(w.color)}<b>${esc(w.label)}</b>${wl && isNum(wl[3]) && isNum(e.concejales) ? `, ${wl[3]} concejales de ${e.concejales}` : ''}` : 'sin votos por lista';
  if (isNum(e.part)) t += `; participación ${esc(NF1.format(e.part))} %`;
  // top 5 lists plus any further list that won seats; open-list towns (votes do not add up to the valid votes) show votes, not %
  const shown = e.lists.filter((l, i) => i < 5 || (isNum(l[3]) && l[3] > 0)), sumV = e.lists.reduce((a, l) => a + (l[2] || 0), 0);
  const open = !e.validos || sumV > e.validos || e.lists.some((l) => l[2] > e.validos);
  const rows = shown.map((l) => {
    const c = (E.parties[l[0]] || {}).color || '#b8b8b8', pc = e.validos ? l[2] / e.validos * 100 : null;
    const nm = String(l[1]).replace(/\s*-\s*EQUIPO\b.*$/i, '');
    return `<li class="el-r"><span class="el-a">${elDot(c)}${esc(nm)}</span><div class="track"><i style="width:${pc == null ? 0 : Math.max(2, Math.min(100, pc))}%;background:${esc(c)}"></i></div><span class="row-v">${open ? esc(NF0.format(l[2] || 0)) + ' votos · ' : (pc == null ? '' : esc(NF1.format(pc)) + ' % · ')}${isNum(l[3]) ? l[3] : '–'}</span></li>`;
  }).join('');
  const seatsShown = shown.reduce((a, l) => a + (l[3] || 0), 0), rest = isNum(e.concejales) ? e.concejales - seatsShown : 0;
  const more = e.lists.length > shown.length || rest > 0 ? ` Solo se muestran las listas más votadas${rest > 0 ? '; ' + rest + (rest === 1 ? ' concejal queda' : ' concejales quedan') + ' en listas no mostradas' : ''}.` : '';
  const cap = open ? 'Cada fila: votos de la lista y concejales (lista abierta: los votos pueden no sumar los votos válidos).' : 'Cada fila: % de votos válidos y concejales.';
  return `<div class="m-el"><p class="cap m-extra">${t}</p><ul class="el-bars" aria-label="Listas más votadas: votos y concejales">${rows}</ul><p class="cap el-note">${cap}${more} La lista más votada no siempre gobierna: la alcaldía depende de los pactos.</p>${tg}</div>`;
}
