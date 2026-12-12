// Red Electrica (REE) ESIOS: electricity generation by technology and demand of Spain (the whole national system,
// islands included), real time -> compact payload. Pure parsing and URL building, no I/O.
// Needs a personal ESIOS token, stored only as the Worker secret ESIOS_TOKEN (wrangler secret put ESIOS_TOKEN). The
// token travels in the x-api-key header of the upstream request and nowhere else: never log or return it.
//
// Indicator ids checked against the live API on 12-12-2026 (all "Potencia", MW, five-minute data, geo 3 "España").
// At 13:30Z the parts below added up to 35.511 MW against a national demand of 35.393 MW (0,3 %: network losses).
// Left out on purpose: 2042 "hidraulica nacional" (= 2067 + 2066 + 2065, read apart), 2050 "generacion auxiliar"
// (0 MW), the peninsular set 546-555 (no islands) and 10004/10351/10352 (57 GW against 33,7 GW of peninsular demand:
// not comparable with the parts).
export const MIX_SOURCE = "Red Eléctrica (REE), ESIOS: generación y demanda en tiempo real, sistema eléctrico nacional";
// Conditions read on 12-12-2026 in section 6.1 of the ESIOS legal notice (esios.ree.es/es/aviso-legal-y-politica-de-privacidad):
// name Red Electrica clearly as the source, do not alter the meaning, give the date of the last update, do not suggest
// that Red Electrica sponsors or supports the reuse, never use its logos or marks.
export const MIX_LICENCE_NOTE =
  "Fuente: Red Eléctrica (esios.ree.es). Reutilización según el aviso legal de ESIOS (apartado 6.1): citar a Red Eléctrica como fuente y la fecha de la última actualización, sin alterar su sentido ni sugerir que Red Eléctrica apoya este uso.";
export const MIX_AREA = "España";
export const MIX_BASE = "https://api.esios.ree.es/indicators/";
export const MIX_GEO = 3; // España
export const MIX_WINDOW_MIN = 60; // five-minute values of the last hour: the newest instant common to every series wins
export const MIX_CURVE_H = 24; // hourly means of the demand

export const MIX_DEMAND = ["demand", 2037]; // Demanda real nacional
// Sources of energy (>= 0 MW).
export const MIX_GEN = [
  ["wind", 2038], // eolica
  ["solar_pv", 2044], // solar fotovoltaica
  ["solar_th", 2045], // solar termica
  ["hydro", 2067], // generacion hidraulica (without pumped storage)
  ["thermal_ren", 2046], // termica renovable (biomasa, biogas)
  ["waste_ren", 2512], // residuos renovables
  ["nuclear", 2039],
  ["ccgt", 2041], // ciclo combinado
  ["cogen", 2051], // cogeneracion
  ["coal", 2040], // carbon
  ["waste_nonren", 2513], // residuos no renovables
  ["engines", 2047], // motores de combustion interna (islands)
  ["gas_turbine", 2048], // turbina de gas (islands)
  ["steam_turbine", 2049], // turbina de vapor (islands)
  ["pump_gen", 2066], // turbinacion de bombeo
];
// Flows that can go either way: negative = energy leaving the system (exports, pumping water uphill), positive = coming in.
export const MIX_FLOWS = [
  ["exchanges", 2043], // intercambios internacionales (France, Portugal, Morocco, Andorra)
  ["pump_use", 2065], // consumo de bombeo (always <= 0)
];
// Renewable by REE's own classification (pumped storage is not renewable).
export const MIX_RENEWABLE = ["wind", "solar_pv", "solar_th", "hydro", "thermal_ren", "waste_ren"];
export const MIX_IDS = [MIX_DEMAND, ...MIX_GEN, ...MIX_FLOWS];

const MIN5 = 300_000, HOUR = 3600_000;
const isoS = (ms) => new Date(ms).toISOString().slice(0, 19) + "Z";

// Both windows are aligned (five minutes / one hour), so the URLs stay the same between two steps.
export function mixUrl(id, now) {
  const t = Math.floor(now.getTime() / MIN5) * MIN5;
  return `${MIX_BASE}${id}?start_date=${isoS(t - MIX_WINDOW_MIN * 60_000)}&end_date=${isoS(t + MIN5 - 1000)}`;
}

// Rolling MIX_CURVE_H whole UTC hours ending with the current one. Spain's offsets are whole hours, so UTC hours are
// local hours too. time_agg=average is explicit: ESIOS sums by default.
export function mixCurveWindow(now) {
  const cur = Math.floor(now.getTime() / HOUR) * HOUR;
  return { from: cur - (MIX_CURVE_H - 1) * HOUR, cur };
}

export function mixCurveUrl(now) {
  const { from, cur } = mixCurveWindow(now);
  return `${MIX_BASE}${MIX_DEMAND[1]}?start_date=${isoS(from)}&end_date=${isoS(cur + HOUR - 1000)}&time_trunc=hour&time_agg=average`;
}

// One ESIOS indicator answer -> { id, at, values: Map(ISO second -> MW) }. Throws when the body is not this indicator
// (wrong id, no values array), without echoing the body. Values of other geos, non-numbers and bad stamps are skipped.
export function parseMixIndicator(text, id) {
  let d;
  try { d = JSON.parse(String(text)); } catch { throw new Error(`mix: indicator ${id} is not JSON`); }
  const ind = d && d.indicator;
  if (!ind || ind.id !== id || !Array.isArray(ind.values)) throw new Error(`mix: indicator ${id} has an unexpected shape`);
  const values = new Map();
  for (const v of ind.values) {
    if (!v || v.geo_id !== MIX_GEO || typeof v.value !== "number" || !Number.isFinite(v.value)) continue;
    const m = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.0+)?Z$/.exec(String(v.datetime_utc || ""));
    if (!m) continue;
    values.set(`${m[1]}Z`, v.value);
  }
  const at = Date.parse(String(ind.values_updated_at || ""));
  return { id, at: Number.isFinite(at) ? at : null, values };
}

// The parsed five-minute indicators (any order) and the parsed hourly demand -> the payload. `at` is the newest
// five-minute instant that every series has; a missing series or no common instant throws (never filled with zeros).
// The curve's last hour is a partial mean when it is the current hour (`partial`).
export function assembleMix(parsed, curve, now) {
  const byId = new Map(parsed.map((p) => [p.id, p]));
  for (const [, id] of MIX_IDS) if (!byId.has(id)) throw new Error(`mix: indicator ${id} missing`);
  const common = [...byId.get(MIX_DEMAND[1]).values.keys()].filter((t) => MIX_IDS.every(([, id]) => byId.get(id).values.has(t))).sort();
  if (!common.length) throw new Error("mix: no instant with every series");
  const at = common[common.length - 1];
  const val = (id) => Math.round(byId.get(id).values.get(at));
  const { from, cur } = mixCurveWindow(now);
  const hours = Array.from({ length: MIX_CURVE_H }, (_, i) => isoS(from + i * HOUR));
  const stamps = parsed.map((p) => p.at).filter((t) => t !== null);
  return {
    area: MIX_AREA,
    unit: "MW",
    at,
    source_updated: stamps.length ? new Date(Math.max(...stamps)).toISOString() : null,
    demand: val(MIX_DEMAND[1]),
    gen: Object.fromEntries(MIX_GEN.map(([k, id]) => [k, val(id)])),
    flows: Object.fromEntries(MIX_FLOWS.map(([k, id]) => [k, val(id)])),
    renewable: MIX_RENEWABLE,
    curve: {
      hours,
      demand: hours.map((h) => (curve.values.has(h) ? Math.round(curve.values.get(h)) : null)),
      partial: curve.values.has(isoS(cur)),
    },
  };
}
