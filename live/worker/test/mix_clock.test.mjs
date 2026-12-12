import { test, mock } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Review 12-12: the route test in mix.test.mjs runs on the real clock, so it cannot see a wrong `now` passed to the URLs
// or to assembleMix. Here the clock is frozen at the capture instant of the verbatim fixtures (2026-12-12 13:44Z).
const NOW = new Date("2026-12-12T13:44:00Z");
mock.timers.enable({ apis: ["Date"], now: NOW.getTime() });
const fx = (name) => readFileSync(new URL(`./fixtures/esios/${name}.json`, import.meta.url), "utf8");
globalThis.caches = { default: { async match() { return undefined; }, async put() {} } };
const calls = [];
globalThis.fetch = async (url) => {
  calls.push(String(url));
  const u = new URL(url);
  return new Response(u.searchParams.get("time_trunc") === "hour" ? fx("curve") : fx(u.pathname.split("/").pop()));
};
const { MIX_IDS, mixUrl, mixCurveUrl } = await import("../src/mix.js");
const { default: worker } = await import("../src/index.js");

test("GET /mix on the capture instant: the exact 19 URLs, the full 24 h curve and a partial last hour", async () => {
  const res = await worker.fetch(new Request("https://x.test/mix"), { ESIOS_TOKEN: "T0K3N" }, { waitUntil() {} });
  assert.equal(res.status, 200);
  const b = await res.json();
  assert.deepEqual(calls.slice().sort(), [...MIX_IDS.map(([, id]) => mixUrl(id, NOW)), mixCurveUrl(NOW)].sort());
  assert.equal(b.updated, NOW.toISOString());
  assert.equal(b.at, "2026-12-12T13:35:00Z");
  assert.equal(b.curve.demand.filter((v) => v === null).length, 0);
  assert.equal(b.curve.demand[0], 39309);
  assert.equal(b.curve.demand[23], 35405);
  assert.equal(b.curve.partial, true);
  mock.timers.reset();
});
