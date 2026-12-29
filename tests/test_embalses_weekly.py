"""Weekly embalses refresh: the guard of the workflow (tools/embalses_weekly.py), the builder that never writes an older
week than the published one, and the catalog that never swaps a published citation for an older one."""
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pipeline.build import catalog, embalses
from pipeline.core import store
from pipeline.sources.miteco_embalses import parse

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests" / "fixtures" / "embalses_mapa_2026-12-08.json").read_text(encoding="utf-8"))
_spec = importlib.util.spec_from_file_location("embalses_weekly", ROOT / "tools" / "embalses_weekly.py")
weekly = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(weekly)

FILES = list(weekly.FILES)


def doc(week: str, n: int = 375, stored: float = 31984, capacity: float = 56049, left_out: int = 0) -> dict:
    return {"meta": {"week": week, "totals": {"count": n, "capacity": capacity, "stored": stored, "left_out": left_out}},
            "items": [[i] for i in range(n)]}


def src(entries: dict, week: str = "2026-12-15") -> list:
    return [{"id": k, "vintage": f"semana del {week}" if k == "miteco_embalses" else None,
             "files": [{"file": "embalses_mapa.json" if k == "miteco_embalses" else "x", "retrieved": v}]}
            for k, v in entries.items()]


def capas(n: int = 375) -> dict:
    return {"meta": {}, "layers": {"airports": {"count": 42}, "reservoirs": {"count": n}}}


OLD_SRC = src({"ine": "2026-11-20", "miteco_embalses": "2026-12-13T12:50:36+00:00", "boja": "2026-11-27"}, "2026-12-08")
NEW_SRC = src({"ine": "2026-11-20", "miteco_embalses": "2026-12-17T06:17:40+00:00", "boja": "2026-11-27"})


class GuardTest(unittest.TestCase):
    def v(self, new_emb, new_src=NEW_SRC, new_capas=None, changed=FILES, today="2026-12-17", fails=()):
        new_capas = new_capas or capas(len(new_emb["items"]))
        return weekly.verdict(doc("2026-12-08"), new_emb, OLD_SRC, new_src, capas(), new_capas, list(changed), today,
                              list(fails))

    def errs(self, *a, **k):
        return " | ".join(self.v(*a, **k)[1])

    def test_newer_week_publishes(self):
        self.assertEqual(self.v(doc("2026-12-15", stored=32500)), (True, []))

    def test_same_week_same_figures_is_nothing_new_not_an_error(self):
        self.assertEqual(self.v(doc("2026-12-08"), new_src=src({"ine": "2026-11-20", "miteco_embalses": "2026-12-17",
                                                                  "boja": "2026-11-27"}, "2026-12-08"), changed=[]), (False, []))

    def test_same_week_corrected_figures_publish(self):
        fixed = src({"ine": "2026-11-20", "miteco_embalses": "2026-12-17", "boja": "2026-11-27"}, "2026-12-08")
        self.assertEqual(self.v(doc("2026-12-08", stored=31990), new_src=fixed), (True, []))

    def test_week_back_future_or_stale_fails(self):
        self.assertIn("the week went back", self.errs(doc("2026-12-01")))
        self.assertIn("after today", self.errs(doc("2026-12-22")))
        self.assertIn("days old", self.v(doc("2026-12-08"), today="2026-12-21")[1][0])

    def test_a_file_outside_the_layer_fails(self):
        self.assertIn("web/data/simple.json", self.errs(doc("2026-12-15"), changed=FILES + ["web/data/simple.json"]))

    def test_only_the_embalses_citation_may_change(self):
        other = copy.deepcopy(NEW_SRC)
        other[0]["files"] = []  # a runner without data/raw would drop ine's citation
        self.assertIn("entries other than miteco_embalses changed: ine", self.errs(doc("2026-12-15"), new_src=other))
        self.assertIn("list of sources changed", self.errs(doc("2026-12-15"), new_src=NEW_SRC[:2]))
        stale = src({"ine": "2026-11-20", "miteco_embalses": "2026-12-17", "boja": "2026-11-27"}, "2026-12-08")
        self.assertIn("does not cite embalses_mapa.json of the week 2026-12-15", self.errs(doc("2026-12-15"), new_src=stale))

    def test_capas_may_change_only_the_reservoirs_count(self):
        bad = capas()
        bad["layers"]["airports"]["count"] = 41
        self.assertIn("besides the reservoirs count", self.errs(doc("2026-12-15"), new_capas=bad))
        self.assertIn("not the number of reservoirs", self.errs(doc("2026-12-15", 374), new_capas=capas(375)))

    def test_a_cut_or_empty_answer_fails(self):
        self.assertIn("went and 0 appeared", self.errs(doc("2026-12-15", 350)))
        self.assertEqual(self.v(doc("2026-12-15", 373))[1], [])  # 2 reservoirs without data that week: fine
        self.assertIn("rows of the service left out", self.errs(doc("2026-12-15", left_out=5)))
        self.assertIn("no stored water", self.errs(doc("2026-12-15", stored=0)))
        self.assertIn("more than 10% of the capacity", self.errs(doc("2026-12-15", stored=20000)))
        self.assertIn("capacity 56049 -> 50000", self.errs(doc("2026-12-15", capacity=50000)))
        self.assertEqual(self.v(doc("2026-12-15"), fails=["boom"])[1], ["embalses check: boom"])

    def test_boundaries(self):
        grown = doc("2026-12-15", 379)
        self.assertIn("0 went and 4 appeared", self.errs(grown, new_capas=capas(379)))
        self.assertEqual(self.v(doc("2026-12-15", 378), new_capas=capas(378))[1], [])
        self.assertEqual(self.v(doc("2026-12-15", left_out=3))[1], [])
        self.assertIn("left out", self.errs(doc("2026-12-15", left_out=4)))
        self.assertEqual(self.v(doc("2026-12-15"), today="2026-12-25")[1], [])  # 10 days old
        self.assertIn("11 days old", self.errs(doc("2026-12-15"), today="2026-12-26"))

    def test_the_citation_must_be_the_service_answer(self):
        other = copy.deepcopy(NEW_SRC)
        other[1]["files"][0]["file"] = "otro.json"
        self.assertIn("does not cite embalses_mapa.json", self.errs(doc("2026-12-15"), new_src=other))


class NeverOlderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for target in (store, embalses, catalog):
            p = mock.patch.object(target, "WEB_DATA", self.tmp)
            p.start()
            self.addCleanup(p.stop)

    def build_embalses(self, published_week, published_at="", local_at="2026-12-13T12:50:36+00:00"):
        if published_week:
            (self.tmp / "embalses.json").write_text(json.dumps(doc(published_week)), encoding="utf-8")
        if published_at:
            (self.tmp / "sources.json").write_text(json.dumps(src({"miteco_embalses": published_at})), encoding="utf-8")
        with mock.patch.object(embalses, "load_interim_payload", return_value={"data": parse(copy.deepcopy(FIX))}), \
                mock.patch.object(embalses, "read_manifest", return_value={"embalses_mapa.json": {"retrieved": local_at}}):
            embalses.build()
        out = json.loads((self.tmp / "embalses.json").read_text(encoding="utf-8"))
        return out["meta"]["week"], len(out["items"])

    def test_embalses_keeps_a_newer_published_week(self):
        self.assertEqual(self.build_embalses("2026-12-15"), ("2026-12-15", 375))  # the cached bulletin (08-12) is older

    def test_embalses_keeps_a_later_download_of_the_same_week(self):
        # the workflow published a correction of the same week, downloaded after the laptop's copy
        self.assertEqual(self.build_embalses("2026-12-08", published_at="2026-12-17T06:17:40+00:00"), ("2026-12-08", 375))

    def test_embalses_writes_the_same_or_a_newer_week(self):
        self.assertEqual(self.build_embalses(None), ("2026-12-08", 5))
        self.assertEqual(self.build_embalses("2026-12-08"), ("2026-12-08", 5))
        self.assertEqual(self.build_embalses("2026-12-08", published_at="2026-12-13T12:50:36+00:00"), ("2026-12-08", 5))
        self.assertEqual(self.build_embalses("2026-12-01"), ("2026-12-08", 5))

    def test_check_compares_the_row_count_only_with_an_interim_of_the_same_week(self):
        built = embalses.build_doc(parse(copy.deepcopy(FIX)))  # week 2026-12-08, 5 rows
        (self.tmp / "embalses.json").write_text(json.dumps(built), encoding="utf-8")
        for week, verdict_ in (("2026-12-01", "PASS"), ("2026-12-08", "FAIL")):
            interim = {"data": {"week": week, "items": built["items"][:4]}}
            with mock.patch.object(embalses, "load_interim_payload", return_value=interim):
                rows = [s for s, m in embalses.check(self.tmp) if "row count" in m or "rows the interim kept" in m]
            self.assertEqual(rows, [verdict_], week)

    def test_catalog_keeps_published_entries_that_cite_newer_files(self):
        published = NEW_SRC + [{"id": "sin_ficheros", "vintage": "BOJA 2024-2025", "files": []}]
        (self.tmp / "sources.json").write_text(json.dumps(published), encoding="utf-8")
        mine = {"file": "embalses_mapa.json", "retrieved": "2026-12-13T12:50:36+00:00"}
        local = {"ine": {"id": "ine", "files": [{"file": "x", "retrieved": "2026-12-01"}]},  # newer locally: replaced
                 "miteco_embalses": {"id": "miteco_embalses", "title": "code", "vintage": "semana del 2026-12-08",
                                     "files": [mine]},   # same file, published later: published vintage and files
                 "boja": {"id": "boja", "files": []},    # other files than published: the local entry
                 "sin_ficheros": None,                   # nothing local: kept as published
                 "nuevo": None}                          # nothing local, never published
        infos = [SimpleNamespace(info=SimpleNamespace(id=k)) for k in local]

        def entry(info, empty=False):
            return local[info.id] or ({"id": info.id, "vintage": None, "files": []} if empty else None)

        with mock.patch.object(catalog, "SOURCES", infos), mock.patch.object(catalog, "LIBRARIES", []), \
                mock.patch.object(catalog, "source_entry", entry):
            catalog.build()
        out = {e["id"]: e for e in json.loads((self.tmp / "sources.json").read_text(encoding="utf-8"))}
        self.assertEqual(list(out), ["ine", "miteco_embalses", "boja", "sin_ficheros", "nuevo"])
        self.assertEqual(out["ine"]["files"][0]["retrieved"], "2026-12-01")
        self.assertEqual(out["miteco_embalses"]["files"][0]["retrieved"], "2026-12-17T06:17:40+00:00")
        self.assertEqual(out["miteco_embalses"]["vintage"], "semana del 2026-12-15")
        self.assertEqual(out["miteco_embalses"]["title"], "code")  # the code's info, the published citation
        self.assertEqual(out["boja"]["files"], [])
        self.assertEqual(out["sin_ficheros"], {"id": "sin_ficheros", "vintage": "BOJA 2024-2025", "files": []})
        self.assertEqual(out["nuevo"], {"id": "nuevo", "vintage": None, "files": []})

    def test_catalog_does_not_redate_a_file_with_the_published_bytes(self):
        # 29-12-2026: the bucket held the same bulletin downloaded three minutes after the published one, and the
        # weekly refresh stopped because sources.json came out with another time
        def cite(name, sha, at):
            return {"file": name, "url": "u", "retrieved": at, "sha256": sha, "bytes": 1}

        published = [{"id": "miteco_embalses", "vintage": "v", "files": [cite("a", "same", "2026-12-27T20:33:45+00:00"),
                                                                          cite("b", "old", "2026-12-27T20:33:45+00:00")]}]
        (self.tmp / "sources.json").write_text(json.dumps(published), encoding="utf-8")
        local = {"id": "miteco_embalses", "vintage": "v", "files": [cite("a", "same", "2026-12-27T20:36:42+00:00"),
                                                                     cite("b", "new", "2026-12-28T06:00:00+00:00"),
                                                                     cite("c", "same", "2026-12-28T06:00:00+00:00")]}
        infos = [SimpleNamespace(info=SimpleNamespace(id="miteco_embalses"))]
        with mock.patch.object(catalog, "SOURCES", infos), mock.patch.object(catalog, "LIBRARIES", []), \
                mock.patch.object(catalog, "source_entry", lambda info, empty=False: copy.deepcopy(local)):
            catalog.build()
        files = json.loads((self.tmp / "sources.json").read_text(encoding="utf-8"))[0]["files"]
        self.assertEqual([(f["file"], f["sha256"], f["retrieved"]) for f in files],
                         [("a", "same", "2026-12-27T20:33:45+00:00"),    # the same bytes: the published time
                          ("b", "new", "2026-12-28T06:00:00+00:00"),     # other bytes: this download's
                          ("c", "same", "2026-12-28T06:00:00+00:00")])   # another file, whatever its bytes

    def test_source_entry_is_none_only_without_any_local_data(self):
        info = SimpleNamespace(id="x", to_dict=lambda: {"id": "x"})
        with mock.patch.object(catalog, "load_interim_payload", side_effect=FileNotFoundError), \
                mock.patch.object(catalog, "read_manifest", return_value={}):
            self.assertIsNone(catalog.source_entry(info))
            self.assertEqual(catalog.source_entry(info, empty=True), {"id": "x", "vintage": None, "files": []})
        with mock.patch.object(catalog, "load_interim_payload", return_value={"vintage": "v"}), \
                mock.patch.object(catalog, "read_manifest", return_value={}):
            self.assertEqual(catalog.source_entry(info), {"id": "x", "vintage": "v", "files": []})

    def test_newest_of_an_entry(self):
        self.assertEqual(catalog.newest({"files": [{"retrieved": "2026-01-02"}, {"retrieved": "2026-03-04"}]}), "2026-03-04")
        self.assertEqual(catalog.newest({"files": []}), "")


class WorkflowTest(unittest.TestCase):
    YML = (ROOT / ".github" / "workflows" / "embalses.yml").read_text(encoding="utf-8")

    def test_triggers_and_steps(self):
        self.assertIn('cron: "17 6 * * 1"', self.YML)  # Monday, as the owner asked
        self.assertNotIn("push:", self.YML)  # contents: write never runs on a push
        for step in ("fetch miteco_embalses --force", "process miteco_embalses", "build embalses capas catalog --force",
                     "embalses_weekly.py guard", "unittest discover", "gh workflow run pages.yml --ref main",
                     "embalses_weekly.py deploy-check --wait"):
            self.assertIn(step, self.YML)
        self.assertIn("git add web/data/embalses.json web/data/capas.json web/data/sources.json", self.YML)
        self.assertNotIn("git add -A", self.YML)
        self.assertNotIn("--force origin", self.YML)
        self.assertNotIn("pull --rebase", self.YML)  # a push that is not a fast-forward fails; the next run starts from main


if __name__ == "__main__":
    unittest.main()
