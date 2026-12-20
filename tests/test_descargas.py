"""Download relay of the weekly refresh: the Worker (descargas/src/index.js) and the pipeline side (fetch._request)."""
import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import fetch

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "descargas" / "src" / "index.js"
TOML = (ROOT / "descargas" / "wrangler.toml").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github" / "workflows" / "datos.yml").read_text(encoding="utf-8")
TOKEN = "t" * 40

RUN = r"""
const { relay, HOSTS } = await import(%(worker)s);
const env = { DESCARGA_TOKEN: %(token)s };
const calls = [];
const fake = async (url, init) => {
  calls.push({ url, method: init.method, headers: init.headers, redirect: init.redirect, cache: init.cache });
  const u = new URL(url);
  if (u.pathname === '/hop') return new Response(null, { status: 302, headers: { Location: '/file.csv' } });
  if (u.pathname === '/away') return new Response(null, { status: 302, headers: { Location: 'https://example.org/x' } });
  if (u.pathname === '/loop') return new Response(null, { status: 302, headers: { Location: '/loop' } });
  if (u.pathname === '/down') throw new TypeError('connection reset');
  if (u.pathname === '/badloc') return new Response(null, { status: 302, headers: { Location: 'http://[bad' } });
  if (u.pathname === '/nothing') return new Response(null, { status: 304 });
  return new Response('a;b\n1;2\n', { status: 200, headers: { 'Content-Type': 'text/csv', 'Content-Length': '999', 'Set-Cookie': 's=1' } });
};
const ask = async (target, { method = 'GET', auth = 'Bearer ' + env.DESCARGA_TOKEN, path = '/api/descarga', e = env, range } = {}) => {
  const h = {}; if (auth) h.Authorization = auth; if (range) h.Range = range;
  const q = target === undefined ? '' : '?url=' + encodeURIComponent(target);
  const r = await relay(new Request('https://hispania.dev' + path + q, { method, headers: h }), e, fake);
  const body = method === 'HEAD' ? null : await r.text();
  return { status: r.status, body, type: r.headers.get('Content-Type'), length: r.headers.get('Content-Length'), cookie: r.headers.get('Set-Cookie') };
};
const S = 'https://sede.sepe.gob.es/';
const out = { hosts: HOSTS };
out.ok = await ask(S + 'file.csv', { range: 'bytes=0-0' });
out.okCall = calls.at(-1);
out.head = await ask(S + 'file.csv', { method: 'HEAD' });
out.hop = await ask(S + 'hop'); out.hopCalls = calls.slice(-2).map((c) => c.url);
out.away = await ask(S + 'away');
out.loop = await ask(S + 'loop');
out.noAuth = await ask(S + 'file.csv', { auth: '' });
out.badAuth = await ask(S + 'file.csv', { auth: 'Bearer ' + 'x'.repeat(40) });
out.shortSecret = await ask(S + 'file.csv', { auth: 'Bearer short', e: { DESCARGA_TOKEN: 'short' } });
out.noSecret = await ask(S + 'file.csv', { auth: 'Bearer ', e: {} });
out.otherHost = await ask('https://example.org/file.csv');
out.http = await ask('http://sede.sepe.gob.es/file.csv');
out.port = await ask('https://sede.sepe.gob.es:8443/file.csv');
out.user = await ask('https://a:b@sede.sepe.gob.es/file.csv');
out.badUrl = await ask('not a url');
out.post = await ask(S + 'file.csv', { method: 'POST' });
out.path = await ask(S + 'file.csv', { path: '/api/otra' });
out.down = await ask(S + 'down');
out.badloc = await ask(S + 'badloc');
out.nothing = await ask(S + 'nothing');
out.cache = calls[0].cache;
out.calls = calls.length;
console.log(JSON.stringify(out));
"""


class Worker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not installed")
        script = RUN % {"worker": json.dumps(WORKER.as_uri()), "token": json.dumps(TOKEN)}
        r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout)

    def test_the_same_hosts_on_both_sides(self):
        self.assertEqual(set(self.o["hosts"]), set(fetch.RELAY_HOSTS))

    def test_an_allowed_file_comes_back_with_its_type_and_no_length_or_cookie(self):
        self.assertEqual((self.o["ok"]["status"], self.o["ok"]["body"]), (200, "a;b\n1;2\n"))
        self.assertEqual(self.o["ok"]["type"], "text/csv")
        self.assertIsNone(self.o["ok"]["length"])
        self.assertIsNone(self.o["ok"]["cookie"])
        self.assertEqual(self.o["okCall"]["headers"].get("Range"), "bytes=0-0")
        self.assertNotIn("Authorization", self.o["okCall"]["headers"])  # the token never leaves the Worker
        self.assertEqual(self.o["okCall"]["redirect"], "manual")
        self.assertEqual(self.o["head"]["status"], 200)

    def test_redirects_are_followed_only_inside_the_hosts(self):
        self.assertEqual(self.o["hop"]["status"], 200)
        self.assertEqual(self.o["hopCalls"], ["https://sede.sepe.gob.es/hop", "https://sede.sepe.gob.es/file.csv"])
        self.assertEqual(self.o["away"]["status"], 403)
        self.assertEqual(self.o["loop"]["status"], 508)

    def test_everything_else_is_refused_before_any_fetch(self):
        for case, status in (("noAuth", 401), ("badAuth", 401), ("shortSecret", 401), ("noSecret", 401),
                             ("otherHost", 403), ("http", 403), ("port", 403), ("user", 403), ("badUrl", 400),
                             ("post", 405), ("path", 404)):
            self.assertEqual(self.o[case]["status"], status, case)
        # ok, head, hop (2), away (1), loop (6), down, badloc, nothing: nothing else reached the network
        self.assertEqual(self.o["calls"], 1 + 1 + 2 + 1 + 6 + 3)

    def test_upstream_trouble_is_a_plain_502_and_nothing_is_cached(self):
        self.assertEqual(self.o["down"]["status"], 502)
        self.assertEqual(self.o["badloc"]["status"], 502)
        self.assertEqual((self.o["nothing"]["status"], self.o["nothing"]["body"]), (304, ""))
        self.assertEqual(self.o["cache"], "no-store")

    def test_only_its_route_and_no_public_copies(self):
        self.assertIn('routes = [{ pattern = "hispania.dev/api/descarga*", zone_name = "hispania.dev" }]', TOML)
        self.assertRegex(TOML, r"(?m)^workers_dev = false$")
        self.assertRegex(TOML, r"(?m)^preview_urls = false$")
        self.assertNotIn("DESCARGA_TOKEN =", TOML)

    def test_it_runs_next_to_the_official_servers(self):
        # from the US edge the SEPE file arrived spliced; placed in Madrid it reads as from Spain
        self.assertIn('[placement]\nregion = "gcp:europe-southwest1"', TOML)


class Pipeline(unittest.TestCase):
    ENV = {"HISPANIA_RELAY_URL": "https://hispania.dev/api/descarga", "HISPANIA_RELAY_TOKEN": TOKEN}

    def test_only_the_relay_hosts_go_through_it_and_only_on_the_runner(self):
        sepe = "https://sede.sepe.gob.es/x/Paro_por_municipios_2026_csv.csv"
        with mock.patch.dict(os.environ, self.ENV):
            r = fetch._request(sepe, "GET", {"Range": "bytes=0-0"})
            self.assertEqual(r.full_url, self.ENV["HISPANIA_RELAY_URL"] + "?url=https%3A%2F%2Fsede.sepe.gob.es%2Fx%2FParo_por_municipios_2026_csv.csv")
            self.assertEqual(r.get_header("Authorization"), "Bearer " + TOKEN)
            self.assertNotIn("Authorization", r.headers)  # an unredirected header: a redirect never carries it
            self.assertEqual(r.get_header("Range"), "bytes=0-0")
            other = fetch._request("https://www.ine.es/jaxiT3/files/t/csv_bdsc/59060.csv")
            self.assertEqual(other.full_url, "https://www.ine.es/jaxiT3/files/t/csv_bdsc/59060.csv")
            self.assertIsNone(other.get_header("Authorization"))
        with mock.patch.dict(os.environ, {"HISPANIA_RELAY_URL": "", "HISPANIA_RELAY_TOKEN": ""}):
            self.assertEqual(fetch._request(sepe).full_url, sepe)

    def test_the_workflow_gives_the_token_only_to_the_refresh(self):
        blocks = re.split(r"\n      - ", WORKFLOW)
        with_token = [b.split("\n", 1)[0] for b in blocks if "secrets.HISPANIA_RELAY_TOKEN" in b]
        self.assertEqual(with_token, ["name: Refresh"])


if __name__ == "__main__":
    unittest.main()
