import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Fixtures: VERBATIM answers of the ESIOS API captured on 2026-12-12 at 13:44Z (the token is in no file): one per
// indicator of MIX_IDS (five-minute values from 12:40Z to 13:44:59Z, 12 instants each) and curve.json (indicator 2037,
// hourly means from 2026-12-11T14:00Z, time_trunc=hour, time_agg=average). Real figures at 13:35Z: demand 35.318 MW,
// photovoltaic 25.223, exports 6.657, pumping 4.249; sources + flows = 35.387 MW (0,2 % over the demand: losses).
const NOW = new Date("2026-12-12T13:44:00Z");
const KEY = "TESTTOKEN0123456789abcdef0123456789abcdef0123456789abcdef01234567";
const fx = (name) => readFileSync(new URL(`./fixtures/esios/${name}.json`, import.meta.url), "utf8");

const store = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { store.set(req.url, res); },
  },
};
// The fake upstream answers by indicator id; the hourly request gets curve.json.
const route = (url) => {
  const u = new URL(url);
  const id = u.pathname.split("/").pop();
  return u.searchParams.get("time_trunc") === "hour" ? fx("curve") : fx(id);
};
let answer = (url) => new Response(route(url), { headers: { "Content-Type": "application/json" } });
const calls = [];
globalThis.fetch = async (url, init) => { calls.push({ url: String(url), headers: init.headers }); return answer(String(url)); };
const mix = await import("../src/mix.js");
const { parseMixIndicator, assembleMix, mixUrl, mixCurveUrl, MIX_IDS, MIX_DEMAND, MIX_GEN, MIX_FLOWS } = mix;
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example", ESIOS_TOKEN: KEY };
const get = (e = env) => worker.fetch(new Request("https://x.test/mix", { headers: { Origin: "https://ok.example" } }), e, { waitUntil() {} });
const parsedAll = () => MIX_IDS.map(([, id]) => parseMixIndicator(fx(String(id)), id));
const curveOf = () => parseMixIndicator(fx("curve"), MIX_DEMAND[1]);

test("18 indicators, no duplicates; demand 2037 and the national set (no peninsular ids, no 2042 or 2050)", () => {
  const ids = MIX_IDS.map(([, id]) => id);
  assert.equal(ids.length, 18);
  assert.equal(new Set(ids).size, 18);
  assert.equal(MIX_DEMAND[1], 2037);
  for (const bad of [546, 551, 552, 1293, 2042, 2050, 10351]) assert.ok(!ids.includes(bad), `${bad} must not be read`);
  assert.equal(MIX_GEN.length + MIX_FLOWS.length + 1, 18);
});

test("URLs: five-minute window of the last hour, aligned; hourly curve of 24 h with time_agg=average; no key in them", () => {
  assert.equal(mixUrl(2038, NOW), "https://api.esios.ree.es/indicators/2038?start_date=2026-12-12T12:40:00Z&end_date=2026-12-12T13:44:59Z");
  assert.equal(mixUrl(2038, new Date("2026-12-12T13:40:00Z")), mixUrl(2038, new Date("2026-12-12T13:44:59Z")));
  assert.equal(mixCurveUrl(NOW), "https://api.esios.ree.es/indicators/2037?start_date=2026-12-11T14:00:00Z&end_date=2026-12-12T13:59:59Z&time_trunc=hour&time_agg=average");
});

test("parse: values by UTC second, other geos and non-numbers skipped; wrong id, wrong shape and non-JSON throw without echoing", () => {
  const p = parseMixIndicator(fx("2044"), 2044);
  assert.equal(p.values.size, 12);
  assert.equal(p.values.get("2026-12-12T13:35:00Z"), 25223);
  assert.equal(p.at, Date.parse("2026-12-12T14:42:05.000+01:00"));
  const doc = JSON.parse(fx("2044"));
  doc.indicator.values.push({ value: 1, datetime_utc: "2026-12-12T13:40:00Z", geo_id: 8741 }, { value: "7", datetime_utc: "2026-12-12T13:40:00Z", geo_id: 3 }, { value: 2, datetime_utc: "yesterday", geo_id: 3 });
  assert.equal(parseMixIndicator(JSON.stringify(doc), 2044).values.size, 12);
  assert.throws(() => parseMixIndicator(fx("2044"), 2038), /indicator 2038 has an unexpected shape/);
  assert.throws(() => parseMixIndicator('{"indicator":{"id":2044}}', 2044), /unexpected shape/);
  assert.throws(() => parseMixIndicator(`<html>${KEY}</html>`, 2044), (e) => /not JSON/.test(e.message) && !e.message.includes(KEY));
});

test("assemble: the newest common instant, real figures, the balance closes within 1 %, 24 h curve with a partial last hour", () => {
  const m = assembleMix(parsedAll(), curveOf(), NOW);
  assert.equal(m.area, "España");
  assert.equal(m.unit, "MW");
  assert.equal(m.at, "2026-12-12T13:35:00Z");
  assert.equal(m.source_updated, "2026-12-12T13:42:05.000Z");
  assert.equal(m.demand, 35318);
  assert.deepEqual(m.gen, { wind: 6622, solar_pv: 25223, solar_th: 617, hydro: 753, thermal_ren: 534, waste_ren: 16, nuclear: 6106, ccgt: 3583, cogen: 1937, coal: 0, waste_nonren: 16, engines: 260, gas_turbine: 83, steam_turbine: 543, pump_gen: 0 });
  assert.deepEqual(m.flows, { exchanges: -6657, pump_use: -4249 });
  const sum = (o) => Object.values(o).reduce((a, b) => a + b, 0);
  assert.ok(Math.abs(sum(m.gen) + sum(m.flows) - m.demand) / m.demand < 0.01);
  for (const v of Object.values(m.gen)) assert.ok(v >= 0);
  assert.deepEqual(m.renewable, ["wind", "solar_pv", "solar_th", "hydro", "thermal_ren", "waste_ren"]);
  assert.equal(m.curve.hours.length, 24);
  assert.equal(m.curve.hours[0], "2026-12-11T14:00:00Z");
  assert.equal(m.curve.hours[23], "2026-12-12T13:00:00Z");
  assert.equal(m.curve.demand[0], 39309);
  assert.equal(m.curve.demand[1], 38142);
  assert.equal(m.curve.demand[23], 35405);
  assert.equal(m.curve.partial, true);
});

test("assemble: a missing series or an instant missing in one series is never filled with zeros", () => {
  const all = parsedAll();
  assert.throws(() => assembleMix(all.filter((p) => p.id !== 2051), curveOf(), NOW), /indicator 2051 missing/);
  const cut = all.map((p) => (p.id === 2043 ? { ...p, values: new Map([...p.values].filter(([t]) => t < "2026-12-12T13:30:00Z")) } : p));
  assert.equal(assembleMix(cut, curveOf(), NOW).at, "2026-12-12T13:25:00Z");
  const none = all.map((p) => (p.id === 2065 ? { ...p, values: new Map() } : p));
  assert.throws(() => assembleMix(none, curveOf(), NOW), /no instant with every series/);
});

test("no token: 503 {error: not configured}, no-store, CORS, upstream never called", async () => {
  const n = calls.length;
  for (const e of [{ ALLOWED_ORIGINS: "https://ok.example" }, { ALLOWED_ORIGINS: "https://ok.example", ESIOS_TOKEN: "" }]) {
    const res = await get(e);
    assert.equal(res.status, 503);
    assert.equal(res.headers.get("Cache-Control"), "no-store");
    assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
    assert.deepEqual(await res.json(), { error: "not configured" });
  }
  assert.equal(calls.length, n);
  assert.equal(store.size, 0);
});

test("upstream fails (500 on one indicator, an error with the token in it, garbage) and no good copy: 502, token nowhere, nothing cached", async () => {
  for (const mk of [
    (url) => (url.includes("/2051?") ? new Response("boom", { status: 500 }) : new Response(route(url))),
    () => { throw new Error(`fetch failed, x-api-key: ${KEY}`); },
    () => new Response(`<html>bad token ${KEY}</html>`, { status: 200 }),
  ]) {
    answer = mk;
    const res = await get();
    const text = await res.text();
    assert.equal(res.status, 502);
    assert.equal(res.headers.get("Cache-Control"), "no-store");
    assert.equal(JSON.parse(text).error, "upstream unavailable");
    assert.ok(!text.includes(KEY), "token leaked: " + text);
  }
  assert.equal(store.size, 0);
});

test("GET /mix: 19 requests with the token only in the x-api-key header, payload, 15 min fresh, then failure -> stale copy", async () => {
  answer = (url) => new Response(route(url), { headers: { "Content-Type": "application/json" } });
  const n = calls.length;
  const res = await get();
  assert.equal(res.status, 200);
  const text = await res.text();
  assert.ok(!text.includes(KEY));
  const b = JSON.parse(text);
  assert.deepEqual(Object.keys(b), ["source", "licence_note", "updated", "stale", "area", "unit", "at", "source_updated", "demand", "gen", "flows", "renewable", "curve"]);
  assert.match(b.source, /^Red Eléctrica \(REE\), ESIOS/);
  assert.match(b.licence_note, /^Fuente: Red Eléctrica \(esios\.ree\.es\)\. .*fecha de la última actualización/);
  assert.equal(b.stale, false);
  assert.equal(b.at, "2026-12-12T13:35:00Z");
  assert.equal(b.gen.solar_pv, 25223);
  assert.equal(b.curve.hours.length, 24);
  const mine = calls.slice(n);
  assert.equal(mine.length, 19);
  for (const c of mine) {
    assert.ok(c.url.startsWith("https://api.esios.ree.es/indicators/"));
    assert.ok(!c.url.includes(KEY));
    assert.equal(c.headers["x-api-key"], KEY);
  }
  assert.equal(mine.filter((c) => c.url.includes("time_trunc=hour")).length, 1);
  assert.ok(store.has("https://live-cache.invalid/fresh/mix") && store.has("https://live-cache.invalid/good/mix"));

  const real = Date.now;
  try {
    Date.now = () => real() + 10 * 60_000;
    await get();
    assert.equal(calls.length, n + 19, "still fresh at 10 min");
    answer = () => { throw new Error(`down ${KEY}`); };
    Date.now = () => real() + 20 * 60_000;
    const again = await get();
    assert.equal(again.status, 200);
    assert.equal(again.headers.get("X-Live-Stale"), "1");
    const st = await again.text();
    assert.ok(!st.includes(KEY));
    const s = JSON.parse(st);
    assert.equal(s.stale, true);
    assert.deepEqual(s.gen, b.gen);
  } finally {
    Date.now = real;
  }
});
