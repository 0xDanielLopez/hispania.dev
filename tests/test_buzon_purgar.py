"""Suggestion box: purgar() deletes the suggestions older than 90 days and the daily cron calls it.

Runs the real buzon/src modules in node against an in-memory SQLite (node:sqlite) that speaks the D1 calls purgar uses.
Invented rows only.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUZON = ROOT / "buzon"

RUN = r"""
import { DatabaseSync } from 'node:sqlite';
const { purgar } = await import(%(buzon)s);
const worker = (await import(%(index)s)).default;
function d1() {
  const db = new DatabaseSync(':memory:');
  db.exec(`CREATE TABLE sugerencias (id INTEGER PRIMARY KEY, idem TEXT UNIQUE NOT NULL, pagina TEXT NOT NULL, tipo TEXT NOT NULL,
    idioma TEXT NOT NULL, texto TEXT NOT NULL, fuente TEXT, estado TEXT NOT NULL DEFAULT 'nueva', creada TEXT NOT NULL)`);
  const stmt = (sql, args) => ({ bind: (...a) => stmt(sql, a), run: async () => ({ success: true, meta: { changes: Number(db.prepare(sql).run(...args).changes) } }) });
  return { db, prepare: (sql) => stmt(sql, []) };
}
const DAY = 864e5;
const iso = (days) => new Date(Date.now() - days * DAY).toISOString();
function fill(D) {
  const ins = D.db.prepare("INSERT INTO sugerencias (idem, pagina, tipo, idioma, texto, creada) VALUES (?1, '/', 'idea', 'es', 'texto inventado', ?2)");
  [['d400', 400], ['d91', 91], ['d90h', 90.01], ['d89', 89], ['d1', 1], ['d0', 0]].forEach(([k, d]) => ins.run(k, iso(d)));
}
const left = (D) => D.db.prepare('SELECT idem FROM sugerencias ORDER BY id').all().map((r) => r.idem);
const out = {};
let D = d1(); fill(D);
out.deleted = await purgar({ DB: D }, 90);
out.left = left(D);
out.bad = [];
for (const v of [0, -1, 1.5, '90x', null]) { try { await purgar({ DB: D }, v); out.bad.push('ran'); } catch (e) { out.bad.push('throws'); } }
D = d1(); fill(D);
const waits = [];
await worker.scheduled({ cron: '17 3 * * *' }, { DB: D }, { waitUntil: (p) => waits.push(p) });
out.cron_waits = waits.length;
out.cron_deleted = await waits[0];
out.cron_left = left(D);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class BuzonPurgarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = RUN % {"buzon": json.dumps((BUZON / "src" / "buzon.js").as_uri()), "index": json.dumps((BUZON / "src" / "index.js").as_uri())}
        r = subprocess.run(["node", "--input-type=module", "-e", src], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        # purgar() logs one line per run (the count only); the result object is the last line.
        lines = r.stdout.strip().splitlines()
        cls.out = json.loads(lines[-1])
        cls.logs = [json.loads(x) for x in lines[:-1]]

    def test_deletes_older_than_90_days_and_keeps_the_rest(self):
        self.assertEqual(self.out["deleted"], 3)
        self.assertEqual(self.out["left"], ["d89", "d1", "d0"])

    def test_logs_only_the_count_of_each_purge(self):
        self.assertEqual(self.logs, [{"buzon_purga": 3, "dias": 90}, {"buzon_purga": 3, "dias": 90}])

    def test_refuses_a_bad_number_of_days(self):
        self.assertEqual(self.out["bad"], ["throws"] * 5)

    def test_daily_cron_purges_with_90_days(self):
        self.assertEqual(self.out["cron_waits"], 1)
        self.assertEqual(self.out["cron_deleted"], 3)
        self.assertEqual(self.out["cron_left"], ["d89", "d1", "d0"])

    def test_wrangler_has_the_daily_cron(self):
        toml = (BUZON / "wrangler.toml").read_text(encoding="utf-8")
        m = re.search(r"^\[triggers\]\s*\ncrons\s*=\s*\[([^\]]*)\]", toml, re.M)
        self.assertIsNotNone(m, "no [triggers] crons in buzon/wrangler.toml")
        self.assertEqual(json.loads("[" + m.group(1) + "]"), ["17 3 * * *"])

    def test_node_check(self):
        for n in ("buzon.js", "index.js"):
            subprocess.run(["node", "--check", str(BUZON / "src" / n)], check=True)


if __name__ == "__main__":
    unittest.main()
