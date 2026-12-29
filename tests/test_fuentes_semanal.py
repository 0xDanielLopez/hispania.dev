"""Weekly refresh of the sources (tools/fuentes_semanal.py, .github/workflows/datos.yml), its copy of data/ in R2
(tools/datos_r2.py) and the pipeline's refusal to build from downloads older than the published ones."""
import datetime as dt
import hashlib
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pipeline.__main__ as cli
from pipeline.sources import BY_ID

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


semanal = _load("fuentes_semanal")
r2 = _load("datos_r2")
WORKFLOW = (ROOT / ".github" / "workflows" / "datos.yml").read_text(encoding="utf-8")
EMBALSES = (ROOT / ".github" / "workflows" / "embalses.yml").read_text(encoding="utf-8")


class Policy(unittest.TestCase):
    def test_every_source_is_either_refreshed_or_says_why_not(self):
        listed = set(semanal.POLICY) | set(semanal.FUERA)
        self.assertEqual(set(BY_ID) - listed, set(), "a new source needs a line in POLICY or FUERA")
        self.assertEqual(listed - set(BY_ID), set(), "POLICY/FUERA name a source that does not exist")
        self.assertEqual(set(semanal.POLICY) & set(semanal.FUERA), set())

    def test_modes_and_cadences(self):
        for sid, (mode, every) in semanal.POLICY.items():
            self.assertIn(mode, ("descubre", "forzar"), sid)
            self.assertIn(every, ("semanal", "mensual", "trimestral"), sid)

    def test_people_and_hand_typed_sources_never_refresh_alone(self):
        for sid in ("wikidata_personajes", "ispa", "nucleares", "boe_sueldos", "miteco_embalses"):
            self.assertIn(sid, semanal.FUERA)

    def test_due_by_date(self):
        weekly = {s for s, (_, e) in semanal.POLICY.items() if e == "semanal"}
        monthly = {s for s, (_, e) in semanal.POLICY.items() if e == "mensual"}
        quarterly = {s for s, (_, e) in semanal.POLICY.items() if e == "trimestral"}
        self.assertEqual(set(semanal.due(dt.date(2026, 12, 22))), weekly)
        self.assertEqual(set(semanal.due(dt.date(2027, 2, 2))), weekly | monthly)
        self.assertEqual(set(semanal.due(dt.date(2027, 1, 5))), weekly | monthly | quarterly)
        self.assertEqual(set(semanal.due(dt.date(2027, 1, 12))), weekly | monthly | quarterly)  # second try
        self.assertEqual(set(semanal.due(dt.date(2027, 1, 19))), weekly)
        self.assertEqual(set(semanal.due(dt.date(2027, 2, 16))), weekly)
        self.assertEqual(semanal.due(dt.date(2026, 12, 22), ["ine", "sepe_paro"]), ["sepe_paro", "ine"])
        with self.assertRaises(SystemExit):
            semanal.due(dt.date(2026, 12, 22), ["wikidata_personajes"])


class Cache(unittest.TestCase):
    def test_the_runner_copies_reused_downloads_and_the_ones_builders_read(self):
        with mock.patch("sys.stdout") as out:
            semanal.main(["lista", "--cache", "--fecha", "2026-12-22"])
        names = "".join(c.args[0] for c in out.write.call_args_list).strip().split(",")
        descubre = [s for s, (m, e) in semanal.POLICY.items() if m == "descubre" and e == "semanal"]
        self.assertEqual(names[:len(descubre)], descubre)
        self.assertTrue(set(semanal.BUILD_RAW) <= set(names))
        self.assertNotIn("sepe_paro", names)  # forzar: downloaded again, only its manifest is copied

    def test_build_raw_folders_exist_here(self):
        raw = ROOT / "data" / "raw"
        if not any((raw / f).is_dir() for f in semanal.BUILD_RAW):  # the runner of embalses.yml has data/raw with the bulletin alone (its run of 24-12-2026 failed here)
            self.skipTest("no raw copy of the builders on this machine")
        self.assertEqual([f for f in semanal.BUILD_RAW if not (raw / f).is_dir()], [])


class ChangedFiles(unittest.TestCase):
    def test_only_new_or_different_bytes_count(self):
        before = {"a.csv": {"sha256": "1", "retrieved": "2026-12-01"}, "b.csv": {"sha256": "2"}}
        same = {"a.csv": {"sha256": "1", "retrieved": "2026-12-20"}, "b.csv": {"sha256": "2"}}
        self.assertEqual(semanal.changed_files(before, same), [])
        self.assertEqual(semanal.changed_files(before, {**same, "b.csv": {"sha256": "3"}}), ["b.csv"])
        self.assertEqual(semanal.changed_files(before, {**same, "c.csv": {"sha256": "4"}}), ["c.csv"])
        self.assertEqual(semanal.changed_files(before, {"a.csv": {"sha256": "1"}}), [])
        self.assertEqual(semanal.changed_files({}, {"a.csv": {"sha256": "1"}}), ["a.csv"])


class HeadCheck(unittest.TestCase):
    M = {"a.csv": {"url": "https://www.ine.es/a.csv", "retrieved": "2026-11-27T12:37:55+00:00", "sha256": "1"},
         "b.csv": {"url": "https://www.ine.es/b.csv", "retrieved": "2026-11-27T12:40:52+00:00", "sha256": "2"}}

    @staticmethod
    def at(**dates):
        return lambda url: dates.get(url.rsplit("/", 1)[1].split(".")[0])

    def test_older_copies_on_the_server_skip_the_download(self):
        old = dt.datetime(2026, 11, 24, 10, 0, 9, tzinfo=dt.timezone.utc)
        self.assertTrue(semanal.server_unchanged(self.M, self.at(a=old, b=old)))

    def test_anything_newer_or_unknown_downloads(self):
        old = dt.datetime(2026, 11, 24, tzinfo=dt.timezone.utc)
        new = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
        self.assertFalse(semanal.server_unchanged(self.M, self.at(a=old, b=new)))
        self.assertFalse(semanal.server_unchanged(self.M, self.at(a=old)))  # no Last-Modified, or HEAD failed
        self.assertFalse(semanal.server_unchanged({}, self.at()))
        self.assertFalse(semanal.server_unchanged({"a.csv": {"url": "u"}}, self.at(u=old)))

    def test_only_fixed_lists_of_ine_tables(self):
        for sid in semanal.HEAD_CHECK:
            self.assertEqual(semanal.POLICY[sid][0], "forzar", sid)
            manifest = ROOT / "data" / "raw" / sid / "manifest.json"
            if manifest.exists():
                for entry in json.loads(manifest.read_text()).values():
                    self.assertTrue(entry["url"].startswith("https://www.ine.es/jaxiT3/files/t/"), sid)


class AsAScript(unittest.TestCase):
    def test_the_pipeline_package_is_found_when_run_as_a_script(self):
        # the workflow runs `python tools/fuentes_semanal.py`; -I drops the current folder from the path, as there
        import subprocess
        import sys
        code = ("import runpy; runpy.run_path('tools/fuentes_semanal.py', run_name='script'); "
                "import pipeline.core.fetch; print('ok')")
        r = subprocess.run([sys.executable, "-I", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "ok", r.stderr[-400:])


class Recovery(unittest.TestCase):
    PUB = [{"id": "sepe_paro", "files": [{"file": "p.csv", "sha256": "old", "retrieved": "2026-12-01"}]},
           {"id": "ine", "files": [{"file": "x.csv", "sha256": "9", "retrieved": "2026-01-01"}]}]

    def test_bucket_ahead_of_git_is_recognised(self):
        ahead = {"sepe_paro": {"p.csv": {"sha256": "new", "retrieved": "2026-12-22"}}, "ine": {"x.csv": {"sha256": "9"}}}
        self.assertEqual(semanal.ahead_of(self.PUB, ahead), ["sepe_paro"])
        behind = {"sepe_paro": {"p.csv": {"sha256": "older", "retrieved": "2026-11-01"}}}
        self.assertEqual(semanal.ahead_of(self.PUB, behind), [])
        self.assertEqual(semanal.ahead_of(self.PUB, {}), [])

    def test_same_figures_are_not_news(self):
        self.assertTrue(semanal.same_data({"data": [1], "vintage": "a"}, {"data": [1], "vintage": "b"}))
        self.assertFalse(semanal.same_data({"data": [1]}, {"data": [2]}))
        self.assertFalse(semanal.same_data({}, {"data": None}))


class SecondTry(unittest.TestCase):
    """refrescar with a fake pipeline: `answers` = what each fetch of a source does, in order (bytes it leaves, "403" or "timeout")."""

    def run_it(self, answers):
        calls, sleeps, clock = [], [], [0.0]
        with tempfile.TemporaryDirectory() as td:
            raw = Path(td) / "raw"
            for sid in answers:
                (raw / sid).mkdir(parents=True)
                (raw / sid / "manifest.json").write_text(json.dumps({"a.bin": {"sha256": "old"}}))

            def pipeline(*args, timeout=None):
                calls.append(args)
                code = 0
                if args[0] == "fetch":
                    left = answers[args[1]].pop(0)
                    if left == "timeout":
                        raise semanal.subprocess.TimeoutExpired("x", timeout)
                    m = raw / args[1] / "manifest.json"
                    if left.startswith("half "):  # one of its files arrived before the error
                        m.write_text(json.dumps({**json.loads(m.read_text()), "b.bin": {"sha256": left[5:]}}))
                        left = "403"
                    if left == "403":
                        code = 1
                    else:
                        m.write_text(json.dumps({**json.loads(m.read_text()), "a.bin": {"sha256": left}}))
                return mock.Mock(returncode=code)

            def sleep(s):
                sleeps.append(s)
                clock[0] += s

            with mock.patch.multiple(semanal, _pipeline=pipeline, published_changes=lambda: [], REPORT=Path(td) / "r" / "report.json", ROOT=Path(td),
                                     _manifest=lambda sid: raw / sid / "manifest.json", HEAD_CHECK=frozenset()), \
                    mock.patch.object(semanal.time, "sleep", sleep), mock.patch.object(semanal.time, "monotonic", lambda: clock[0]), mock.patch("builtins.print") as out:
                report = semanal.refrescar(list(answers))
                code = semanal.fallos()
            left = {sid: json.loads((raw / sid / "manifest.json").read_text()) for sid in answers}
        return report, code, [c[1] for c in calls if c[0] == "fetch"], sleeps, left, [str(c.args[0]) for c in out.call_args_list if c.args]

    def test_a_short_outage_no_longer_fails_the_run(self):
        report, code, fetched, sleeps, left, said = self.run_it({"dgt_radares": ["403", "new"], "ine_ipva": ["old"]})
        self.assertEqual(fetched, ["dgt_radares", "ine_ipva", "dgt_radares"])  # after all the others
        self.assertEqual(sleeps, [semanal.RETRY_AFTER])
        self.assertEqual((report["failed"], report["retried"], list(report["changed"]), report["unchanged"], code), ({}, ["dgt_radares"], ["dgt_radares"], ["ine_ipva"], 0))
        self.assertIn("::notice::dgt_radares: the first fetch failed, the second one worked", said)

    def test_down_twice_fails_and_keeps_the_old_manifest(self):
        report, code, fetched, sleeps, left, said = self.run_it({"dgt_radares": ["half x", "403"], "renfe_gtfs": ["403", "old"]})
        self.assertEqual(fetched, ["dgt_radares", "renfe_gtfs", "dgt_radares", "renfe_gtfs"])
        self.assertEqual(sleeps, [semanal.RETRY_AFTER, 0.0])  # both waits run at the same time
        self.assertEqual((report["failed"], report["unchanged"], report["changed"], code), ({"dgt_radares": "fetch"}, ["renfe_gtfs"], {}, 1))
        self.assertEqual(left["dgt_radares"], {"a.bin": {"sha256": "old"}})
        self.assertIn("::error::dgt_radares: fetch failed twice; the published data of this source is the previous one", said)

    def test_a_file_that_arrived_in_the_first_try_counts(self):
        report, code, *_ = self.run_it({"boja": ["half x", "old"]})
        self.assertEqual((report["changed"], code), ({"boja": ["b.bin"]}, 0))

    def test_a_source_that_ran_out_of_time_is_not_tried_again(self):
        report, code, fetched, sleeps, *_ = self.run_it({"boja": ["timeout"]})
        self.assertEqual((fetched, sleeps, report["failed"], report["retried"], code), (["boja"], [], {"boja": "fetch"}, [], 1))


class Guardia(unittest.TestCase):
    SRC = [{"id": "sepe_paro", "files": [{"file": "paro_2026.csv", "sha256": "1"}]},
           {"id": "ine", "files": [{"file": "x.csv", "sha256": "9"}]}]

    def run_verdict(self, report=None, changes=None, new_sources=None, sizes=None, parse_errors=()):
        report = {"finished": True, "changed": {"sepe_paro": ["paro_2026.csv"]}, "errors": [], **(report or {})}
        changes = [("M", "web/data/simple.json"), ("M", "web/data/sources.json")] if changes is None else changes
        new_sources = new_sources if new_sources is not None else [
            {"id": "sepe_paro", "files": [{"file": "paro_2026.csv", "sha256": "2"}]}, self.SRC[1]]
        return semanal.verdict(report, changes, self.SRC, new_sources, sizes or {}, list(parse_errors))

    def test_a_clean_refresh_publishes(self):
        self.assertEqual(self.run_verdict(), (True, []))

    def test_nothing_new_publishes_nothing_and_is_no_error(self):
        self.assertEqual(self.run_verdict(report={"changed": {}}, changes=[], new_sources=self.SRC), (False, []))

    def test_refused(self):
        cases = {
            "did not finish": dict(report={"finished": False}),
            "outside web/data": dict(changes=[("M", "web/data/simple.json"), ("M", "pipeline/build/simple.py")]),
            "deleted": dict(changes=[("D", "web/data/ficha/41.json")]),
            "gained or lost": dict(new_sources=self.SRC[:1]),
            "not refreshed": dict(new_sources=[self.SRC[0], {"id": "ine", "files": []}]),
            "does not parse": dict(parse_errors=["web/data/simple.json"]),
            "shrank": dict(sizes={"web/data/simple.json": (1_000_000, 600_000)}),
        }
        for what, kw in cases.items():
            publish, errs = self.run_verdict(**kw)
            self.assertFalse(publish, what)
            self.assertTrue(any(what in e for e in errs), (what, errs))

    def test_small_files_and_new_files_may_change_size(self):
        self.assertEqual(self.run_verdict(sizes={"web/data/a.json": (1_500, 10), "web/data/b.json": (None, 50)}),
                         (True, []))
        self.assertTrue(self.run_verdict(changes=[("M", "data/reference/economy.json")])[0])


class Workflow(unittest.TestCase):
    def test_steps_in_order(self):
        steps = ["datos_r2.py bajar", "fuentes_semanal.py refrescar", "fuentes_semanal.py guardia",
                 "python -m unittest discover -s tests", "datos_r2.py subir", "git add web/data data/reference",
                 "git push", "fuentes_semanal.py deploy-check", "fuentes_semanal.py fallos"]
        body = WORKFLOW[WORKFLOW.index("    steps:"):]  # the header comment names some of them too
        at = [body.find(s) for s in steps]
        self.assertNotIn(-1, at, dict(zip(steps, at)))
        self.assertEqual(at, sorted(at))

    def test_weekly_schedule_and_one_writer_at_a_time(self):
        self.assertRegex(WORKFLOW, r'cron: "\d+ \d+ \* \* [0-6]"')
        for wf in (WORKFLOW, EMBALSES):
            self.assertRegex(wf, r"concurrency:\s*\n\s*group: datos\b")

    def test_bucket_keys_only_where_the_bucket_is_used(self):
        for block in re.split(r"\n      - ", WORKFLOW):
            if "secrets.R2_" in block:
                self.assertRegex(block, r"datos_r2\.py (bajar|subir)", block[:80])

    def test_embalses_workflow_keeps_the_bucket_current(self):
        self.assertIn("datos_r2.py subir --raw miteco_embalses", EMBALSES)
        step = next(b for b in re.split(r"\n      - ", EMBALSES) if "datos_r2.py subir" in b)
        # also in a run with nothing new (it repeats an upload that failed), never after a guard that failed or a
        # commit that was not pushed, and only with the published bytes
        self.assertIn("steps.guard.outcome == 'success'", step)
        self.assertIn("(steps.guard.outputs.publish != 'true' || steps.push.outcome == 'success')", step)
        self.assertIn("if git diff --quiet HEAD -- web/data/sources.json; then", step)


class Signature(unittest.TestCase):
    def test_aws_documented_example(self):
        # "Example: GET Object" of the AWS Signature Version 4 documentation for S3
        h = r2.sign("GET", "examplebucket.s3.amazonaws.com", "/test.txt", {}, {"Range": "bytes=0-9"}, r2.EMPTY_SHA,
                    "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "us-east-1",
                    dt.datetime(2013, 5, 24, tzinfo=dt.timezone.utc))
        self.assertTrue(h["Authorization"].endswith(
            "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"))
        self.assertIn("SignedHeaders=host;range;x-amz-content-sha256;x-amz-date", h["Authorization"])


class FakeBucket:
    """index.json with ETags, objects in a dict; `race` writes the index once behind the caller's back."""

    def __init__(self):
        self.objects, self.index, self.etag, self.race = {}, {"files": {}}, None, None

    def get_index(self):
        return json.loads(json.dumps(self.index)), self.etag

    def put_index(self, index, etag):
        if self.race:
            self.index, self.race = self.race(self.index), None
            self.etag = f"e{len(json.dumps(self.index))}x"
        if etag != self.etag:
            raise r2.R2Error(412, "PreconditionFailed")
        self.index, self.etag = index, f"e{len(json.dumps(index))}"

    def put_file(self, key, path):
        self.objects[key] = Path(path).read_bytes()

    def get_file(self, key, path):
        Path(path).write_bytes(self.objects[key])


def _tree(root: Path, files: dict):
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)


class Copy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a, self.b = Path(self.tmp.name) / "a", Path(self.tmp.name) / "b"
        _tree(self.a, {"raw/sepe/paro.csv": b"1,2", "raw/sepe/manifest.json": b"{}", "raw/ine/x.csv": b"big",
                       "raw/ine/manifest.json": b"{ }", "raw/.r2-hashes.json": b"{}", "raw/ine/y.csv.part": b"cut",
                       "interim/sepe.json": b"{}"})

    def test_up_then_down_copies_only_what_differs(self):
        bucket = FakeBucket()
        self.assertEqual(r2.cmd_subir(bucket, None, True, data=self.a), 5)  # hidden files and *.part stay home
        self.assertNotIn("raw/ine/y.csv.part", bucket.index["files"])
        self.assertEqual(r2.cmd_subir(bucket, None, True, data=self.a), 0)
        self.assertEqual(r2.cmd_bajar(bucket, ["sepe"], True, data=self.b, manifests=True), 4)
        self.assertEqual((self.b / "raw/sepe/paro.csv").read_bytes(), b"1,2")
        self.assertTrue((self.b / "raw/ine/manifest.json").exists())
        self.assertFalse((self.b / "raw/ine/x.csv").exists())
        (self.a / "raw/sepe/paro.csv").write_bytes(b"1,2,3")
        self.assertEqual(r2.cmd_subir(bucket, ["sepe"], True, data=self.a), 1)
        self.assertEqual(r2.cmd_bajar(bucket, ["sepe"], True, data=self.b), 1)
        self.assertEqual((self.b / "raw/sepe/paro.csv").read_bytes(), b"1,2,3")

    def test_a_download_with_other_bytes_is_refused(self):
        bucket = FakeBucket()
        r2.cmd_subir(bucket, ["sepe"], False, data=self.a)
        bucket.objects["raw/sepe/paro.csv"] = b"tampered"
        with self.assertRaises(RuntimeError):
            r2.cmd_bajar(bucket, ["sepe"], False, data=self.b)
        self.assertFalse((self.b / "raw/sepe/paro.csv").exists())

    def test_two_writers_do_not_drop_each_others_entries(self):
        bucket = FakeBucket()
        bucket.race = lambda idx: r2.merge_index(idx, {"interim/other.json": {"sha256": "z", "bytes": 1}})
        r2.cmd_subir(bucket, ["sepe"], False, data=self.a)
        self.assertIn("interim/other.json", bucket.index["files"])
        self.assertIn("raw/sepe/paro.csv", bucket.index["files"])

    def test_manifests_go_up_last(self):
        keys = ["raw/a/manifest.json", "interim/a.json", "raw/a/x.csv", "raw/b/manifest.json", "raw/b/y.csv"]
        up = r2.plan({k: "new" for k in keys}, {}, "subir", None, True)
        self.assertEqual(up, ["raw/a/x.csv", "raw/b/y.csv", "interim/a.json", "raw/a/manifest.json",
                              "raw/b/manifest.json"])

    def test_keys_that_would_leave_data_are_refused(self):
        for bad in ("interim/../../tools/x.py", "raw/../x", "/etc/passwd", "raw//x", "web/data/x.json", "raw"):
            self.assertFalse(r2.safe_key(bad), bad)
        self.assertTrue(r2.safe_key("raw/natural_earth/v5.1.2/ne.geojson"))

    def test_direction_follows_what_is_published(self):
        pub = Path(self.tmp.name) / "sources.json"
        bucket = FakeBucket()
        r2.cmd_subir(bucket, ["sepe"], True, data=self.a, published=pub)
        # the bucket (and the site) moved on; this machine still has the old download
        (self.a / "raw/sepe/manifest.json").write_text(json.dumps({"paro.csv": {"sha256": "old", "retrieved": "2026-11-01"}}))
        pub.write_text(json.dumps([{"id": "sepe", "files": [{"file": "paro.csv", "sha256": "new", "retrieved": "2026-12-22"}]}]))
        with self.assertRaises(SystemExit):
            r2.cmd_subir(bucket, ["sepe"], True, data=self.a, published=pub)
        r2.cmd_subir(bucket, ["sepe"], True, data=self.a, published=pub, forzar=True)
        # newer work here, not yet published: bajar leaves it alone
        (self.b / "raw/sepe").mkdir(parents=True)
        (self.b / "raw/sepe/paro.csv").write_bytes(b"mine")
        (self.b / "raw/sepe/manifest.json").write_text(json.dumps({"paro.csv": {"sha256": "mine", "retrieved": "2026-12-23"}}))
        self.assertEqual(r2.cmd_bajar(bucket, ["sepe"], False, data=self.b, published=pub), 0)
        self.assertEqual((self.b / "raw/sepe/paro.csv").read_bytes(), b"mine")
        self.assertEqual(r2.cmd_bajar(bucket, ["sepe"], False, data=self.b, published=pub, forzar=True), 2)

    def test_selection(self):
        self.assertTrue(r2.wanted("raw/ine/manifest.json", ["sepe"], False, manifests=True))
        self.assertFalse(r2.wanted("raw/ine/x.csv", ["sepe"], False, manifests=True))
        self.assertFalse(r2.wanted("interim/sepe.json", [], False))
        self.assertTrue(r2.wanted("raw/ine/x.csv", None, False))
        self.assertFalse(r2.wanted("index.json", None, True))


class BehindPublished(unittest.TestCase):
    def check(self, mine: dict, published: list):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "sources.json").write_text(json.dumps(published))
            with mock.patch.object(cli, "WEB_DATA", Path(d)), \
                    mock.patch.object(cli.fetch, "read_manifest", lambda sid: mine.get(sid, {})):
                return cli.behind_published()

    PUB = [{"id": "sepe_paro", "files": [{"file": "paro_2026.csv", "sha256": "new", "retrieved": "2026-12-22T06:00"}]}]

    def test_older_other_bytes_here_is_behind(self):
        mine = {"sepe_paro": {"paro_2026.csv": {"sha256": "old", "retrieved": "2026-11-28T14:11"}}}
        self.assertEqual(self.check(mine, self.PUB), ["sepe_paro/paro_2026.csv"])
        with mock.patch.object(cli, "behind_published", return_value=["sepe_paro/paro_2026.csv"]):
            with self.assertRaises(SystemExit) as e:
                cli.refuse_if_behind(False)
            self.assertIn("datos_r2.py bajar", str(e.exception))
            cli.refuse_if_behind(True)

    def test_same_bytes_newer_here_or_nothing_here_is_not(self):
        same = {"sepe_paro": {"paro_2026.csv": {"sha256": "new", "retrieved": "2026-11-28T14:11"}}}
        newer = {"sepe_paro": {"paro_2026.csv": {"sha256": "mine", "retrieved": "2026-12-23T00:00"}}}
        for mine in (same, newer, {}):
            self.assertEqual(self.check(mine, self.PUB), [])

    def test_the_committed_data_is_not_behind_this_checkout(self):
        # On a machine with data/raw, a commit must not cite downloads newer than the ones here; on a runner without
        # data/raw there is nothing to compare.
        self.assertEqual(cli.behind_published(), [])


if __name__ == "__main__":
    unittest.main()
