"""Weekly refresh of the sources whose data changes upstream (.github/workflows/datos.yml, owner's choice 20-12-2026).

The runner has no data/ of its own: the workflow first copies data/interim, every raw manifest and the downloads of the
sources due today from the private R2 bucket (tools/datos_r2.py bajar). Then:

  python tools/fuentes_semanal.py lista [--solo a,b] [--fecha AAAA-MM-DD] [--cache]
                                     sources due today, comma separated; --cache: only those whose plain fetch reuses
                                     the downloads (the runner copies those from the bucket, the others it downloads)
  python tools/fuentes_semanal.py refrescar [--solo a,b] [--fecha ...]     the refresh itself (steps below)
  python tools/fuentes_semanal.py guardia                                  publish=true|false and fuentes=... for $GITHUB_OUTPUT
  python tools/fuentes_semanal.py deploy-check [--wait SECONDS]             the site serves the web/data of HEAD
  python tools/fuentes_semanal.py fallos                                   exit 1 if a source failed to download or process

refrescar:
1. `pipeline build --force` with the copied data must give exactly the committed web/data and data/reference. If not,
   and the copy holds downloads newer than the published ones (a past run uploaded them and then could not push),
   those sources are published now, through the same guard. Otherwise the bucket is behind git (someone processed a
   source and did not run `datos_r2.py subir`) or a builder does not repeat itself: nothing is downloaded, the run fails.
2. Each due source is fetched (plain fetch for "descubre", --force for "forzar"). A source counts as changed when a
   raw file's sha256 changed or a file appeared; otherwise its manifest.json is put back as it was, so a re-download
   of the same bytes does not move the "retrieved" dates that sources.json cites. A source whose fetch failed gets one
   more try after all the others, RETRY_AFTER seconds after it failed (not one that ran out of FETCH_TIMEOUT).
3. The changed sources are processed one by one. One whose new interim holds the same figures as before goes back to
   its old manifest and interim (bytes that differ with nothing new do not publish anything). Then `pipeline build`
   rebuilds only what depends on the rest (the force build of step 1 left every output newer than its inputs) and
   `pipeline check` must pass.
A source that fails to download or process is put back as it was (its old data keeps being published) and is
reported; the run publishes the others and then fails, so GitHub mails the owner.

guardia refuses to publish (and fails) when: refrescar did not finish; a file outside web/data/ and data/reference/
changed or was deleted; sources.json gained or lost a source, or changed the entry of a source that was not refreshed;
a changed JSON file does not parse; a changed file lost more than 30 % of its size.

Sources not listed in POLICY do not refresh alone; FUERA says why for each one (tests/test_fuentes_semanal.py fails
when a source is in neither). Standard library only; the pipeline runs as `python -m pipeline`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # run as `python tools/fuentes_semanal.py`: the pipeline package lives in ROOT
    sys.path.insert(0, str(ROOT))
RAW = ROOT / "data" / "raw"
REPORT = ROOT / "out" / "fuentes_semanal.json"  # out/ is git-ignored
SITE = "https://hispania.dev/"
PUBLISHED = ("web/data/", "data/reference/")
FETCH_TIMEOUT = 90 * 60  # seconds per source: 2.6 GB of INE tables at ~1 MB/s from a GitHub runner take ~48 min
PROCESS_TIMEOUT = 60 * 60
RETRY_AFTER = 10 * 60  # seconds from a failed fetch to its second try: on 22-12-2026 the DGT answered 403 to everybody for a few minutes
MAX_SHRINK = 0.30
SMALL = 2_000  # bytes: a file this small may shrink freely

# id -> (how to fetch, how often). descubre: a plain fetch finds the new release by itself. forzar: the new data
# comes at the same address, only `fetch --force` sees it. semanal = every run; mensual = the runs of days 1-14 of a
# month (two tries); trimestral = the same in January, April, July and October. Classification of 20-12-2026: each
# source's fetch read and checked by a second reader (det: report-hispania 20-12).
POLICY = {
    "boja": ("descubre", "semanal"),
    "dgt_parque": ("descubre", "semanal"),
    "dgt_radares": ("forzar", "semanal"),
    "hacienda_pmp": ("descubre", "semanal"),
    "ine_ipva": ("forzar", "semanal"),
    "miterd_aforos": ("forzar", "semanal"),
    "renfe_gtfs": ("forzar", "semanal"),
    "sepe_paro": ("forzar", "semanal"),
    "ss_afiliados": ("descubre", "semanal"),
    "catastro_ibi": ("forzar", "mensual"),
    "eurostat_airports": ("forzar", "mensual"),
    "hacienda_deuda_viva": ("forzar", "mensual"),
    "ine_balance": ("forzar", "mensual"),
    "ine_housing": ("forzar", "mensual"),
    "miterd_recarga": ("forzar", "mensual"),
    "ourairports": ("forzar", "mensual"),
    "tdtchannels": ("forzar", "mensual"),
    "wikidata_heritage": ("forzar", "mensual"),
    # these find their newest edition or period by themselves (20-12-2026); the INE ones go through HEAD_CHECK
    "auf": ("descubre", "mensual"),
    "ine_dirce": ("forzar", "mensual"),
    "ine_employment": ("forzar", "mensual"),
    "ine_gini": ("forzar", "mensual"),
    "ine_income_sources": ("forzar", "mensual"),
    "interior_crime": ("descubre", "mensual"),
    "sanidad_cnh": ("descubre", "mensual"),
    "hacienda_conprel_programas": ("forzar", "trimestral"),
    "ine": ("forzar", "trimestral"),
    "ine_age": ("forzar", "trimestral"),
    "ine_migration": ("forzar", "trimestral"),
    "gisco_lau": ("descubre", "trimestral"),
    "junta_menores": ("descubre", "trimestral"),
}

# Raw folders that builders read directly (not through data/interim), so `build --force` needs them on the runner:
# measured 20-12-2026 with an audit hook on every file a full `pipeline build --force` opens. A new one shows up as a
# failed step 1 (FileNotFoundError) or, for the Sevilla layers, as a download during the build.
BUILD_RAW = ("boe_sueldos", "dera_hidrografia", "gencat_mossos", "ide_sevilla_aparcabicis", "ide_sevilla_barrios",
             "ide_sevilla_carril_bici", "ine_ipva", "ine_salarios", "ine_sections", "ispa", "natural_earth")

_FIXED = "fixed release or history: it does not change upstream"
_HAND = "a file received or typed by hand, checked by a person"
FUERA = {
    "aeat_irpf": "the pages of each edition have names that cannot be predicted (a hash): a new edition needs a code change",
    "atlas_elecciones_republica": _FIXED,
    "argos_depuradoras": "names of plants and municipalities joined by name, with a table of exceptions: a person reviews each update",
    "boe_sueldos": _HAND,
    "boja_aglomeraciones": "one order of the official gazette: a new one has another address, and a person reviews which towns change",
    "etopo": _FIXED,
    "gencat_depuradoras": "names of municipalities and settlements read from 315 sheets and matched by name: a person reviews each update",
    "gencat_mossos": _HAND,
    "gppd": _FIXED,
    "hacienda_conprel": "the newest year is first a provisional advance at the same address as the final one: a person chooses",
    "hacienda_sepg": _HAND,
    "ine_salarios": _HAND,
    "interior_fallecidos": _FIXED,
    "interior_historia_votos": _FIXED,
    "interior_municipales": _FIXED,
    "interior_municipales_1979": _FIXED,
    "ispa": "pay of named officials: a person reviews each update",
    "mapspainhist_censos": _FIXED,
    "miteco_aguas_bano": _HAND,
    "miteco_embalses": "refreshed by its own workflow, embalses.yml (Monday and Thursday)",
    "miterd_edar": _HAND,
    "nap_tussam": "needs the NAP key and feeds the city map, which this build does not make",
    "natural_earth": _FIXED,
    "natural_earth_infra": _FIXED,
    "nucleares": _HAND,
    "ohm_historia": _FIXED,
    "prtr": "farms of natural persons in the register: a person reviews each new year against the rule for 1 or 2 complexes",
    "serpavi": "the name of a new file cannot be predicted and there is no listing to read: a new one needs a code change",
    "setelec_cobertura": "the file name changes with each edition and its period is checked in the code: a new one needs a code change",
    "wikidata_personajes": "people: a person reviews each update",
    "worldcover": _FIXED,
    "pigss_aglomeraciones": "a table read by hand from eight resolutions, reviewed every five years: a person reads the new ones",
    "augas_galicia": "a table read by hand from the forms of the register: a person reads the new ones",
    "ura_aglomeraciones": "read point by point and completed by hand from cut descriptions: a person reviews each update",
}


def due(today: dt.date, only: list[str] | None = None) -> list[str]:
    if only:
        unknown = [s for s in only if s not in POLICY]
        if unknown:
            sys.exit(f"not in POLICY: {', '.join(unknown)}")
        return [s for s in POLICY if s in only]
    early = today.day <= 14  # two weekly runs a month: a source that failed in the first gets a second try
    keep = {"semanal": True, "mensual": early, "trimestral": early and today.month in (1, 4, 7, 10)}
    return [s for s, (_, every) in POLICY.items() if keep[every]]


def file_shas(manifest: dict) -> dict[str, str]:
    return {name: meta.get("sha256", "") for name, meta in manifest.items()}


def changed_files(before: dict, after: dict) -> list[str]:
    """Raw files that are new or whose sha256 changed (a file that disappeared from the manifest does not count)."""
    b, a = file_shas(before), file_shas(after)
    return sorted(n for n, sha in a.items() if b.get(n) != sha)


def _manifest(sid: str) -> Path:
    return RAW / sid / "manifest.json"


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


# Sources made of a fixed list of big INE tables (4.6 GB in all): a HEAD per file says whether the server has a newer
# copy than the one downloaded (INE sends Last-Modified, checked 20-12-2026), so an unchanged quarter costs 9 requests
# and not an hour of downloads. Only for these: a source whose list of files grows (a new year) needs its fetch.
HEAD_CHECK = frozenset({"ine", "ine_age", "ine_migration", "ine_dirce", "ine_employment", "ine_gini", "ine_income_sources"})


def _last_modified(url: str) -> dt.datetime | None:
    from email.utils import parsedate_to_datetime
    from pipeline.core import fetch
    try:
        with urllib.request.urlopen(fetch._request(url, "HEAD"), timeout=60) as r:
            value = r.headers.get("Last-Modified")
        return parsedate_to_datetime(value) if value else None
    except (OSError, ValueError, TypeError):
        return None


def server_unchanged(manifest: dict, last_modified=_last_modified) -> bool:
    """True when every file of the manifest answers with a Last-Modified no later than its download."""
    if not manifest:
        return False
    for entry in manifest.values():
        try:
            got = dt.datetime.fromisoformat(entry["retrieved"])
        except (KeyError, TypeError, ValueError):
            return False
        changed = last_modified(entry.get("url", ""))
        if changed is None or got.tzinfo is None or changed > got:
            return False
    return True


def _pipeline(*args: str, timeout: int | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "pipeline", *args]
    print("$ " + " ".join(cmd[1:]), flush=True)
    return subprocess.run(cmd, cwd=ROOT, timeout=timeout)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def published_changes() -> list[tuple[str, str]]:
    """(status, path) of changed, new or deleted files under web/data/ and data/reference/, and anything else."""
    out = []
    for line in _git("status", "--porcelain=v1", "--untracked-files=all").splitlines():
        status, path = line[:2], line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        out.append((status.strip() or "?", path.strip('"')))
    return out


def ahead_of(published: list, manifests: dict[str, dict]) -> list[str]:
    """Sources whose local manifest cites a download with other bytes, retrieved later than the published citation:
    the bucket copy is ahead of git (a past run uploaded and then could not push)."""
    out = []
    for entry in published or []:
        mine = manifests.get(entry.get("id"), {})
        for f in entry.get("files") or []:
            m = mine.get(f.get("file"))
            if m and m.get("sha256") != f.get("sha256") and (m.get("retrieved") or "") > (f.get("retrieved") or ""):
                out.append(entry["id"])
                break
    return out


def same_data(old: dict, new: dict) -> bool:
    """Two interim files hold the same figures (the vintage text or the processing time may differ)."""
    return bool(old) and old.get("data") == new.get("data")


def refrescar(sources: list[str]) -> dict:
    report = {"due": sources, "changed": {}, "unchanged": [], "recovered": [], "failed": {}, "retried": [], "finished": False,
              "errors": []}

    def save():
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(report, indent=1, ensure_ascii=False))

    save()
    # 1. the copy in the bucket must rebuild exactly what is published
    if _pipeline("build", "--force", "--behind-ok").returncode != 0:
        report["errors"].append("pipeline build --force failed with the copied data")
        save()
        return report
    drift = [p for s, p in published_changes() if p.startswith(PUBLISHED)]
    if drift:
        try:
            head_sources = json.loads(_git("show", "HEAD:web/data/sources.json"))
        except (subprocess.CalledProcessError, ValueError):
            head_sources = []
        ahead = ahead_of(head_sources, {e["id"]: _read(_manifest(e["id"])) for e in head_sources})
        if not ahead:
            report["errors"].append("the copied data does not rebuild the published files (bucket behind git, or a "
                                    "builder that does not repeat itself): " + ", ".join(drift[:20]))
            save()
            return report
        # a past run uploaded its downloads and then could not push: publish them now, through the same guard
        report["recovered"] = ahead
        for sid in ahead:
            report["changed"][sid] = ["(the bucket copy is ahead of git)"]
    # 2. fetch
    saved: dict[str, bytes | None] = {}  # manifest as it was, until the source is processed
    before: dict[str, dict] = {}  # the same, parsed

    def fetch(sid: str, last: bool) -> bool:
        """False: it failed and may be tried again (nothing is put back yet: a file that did arrive counts as new in the next try)."""
        path, args = _manifest(sid), ["fetch", sid] + (["--force"] if POLICY[sid][0] == "forzar" else [])
        try:
            ok = _pipeline(*args, timeout=FETCH_TIMEOUT).returncode == 0
        except subprocess.TimeoutExpired:
            ok, last = False, True
        if not ok and not last:
            return False
        new = changed_files(before[sid], _read(path)) if ok else []
        if not ok:
            report["failed"][sid] = "fetch"
        elif new:
            report["changed"].setdefault(sid, []).extend(new)
            save()
            return True
        else:
            report["unchanged"].append(sid)
        _restore(path, saved.pop(sid))  # same bytes, or a failed fetch: the manifest stays as it was
        save()
        return True

    again: dict[str, float] = {}  # source -> when its first try failed
    for sid in sources:
        path = _manifest(sid)
        before[sid] = _read(path)
        if POLICY[sid][0] == "forzar" and sid in HEAD_CHECK and server_unchanged(before[sid]):
            report["unchanged"].append(sid)
            save()
            continue
        saved[sid] = path.read_bytes() if path.exists() else None
        if not fetch(sid, last=False):
            again[sid] = time.monotonic()
    for sid, failed_at in again.items():
        wait = max(0.0, failed_at + RETRY_AFTER - time.monotonic())
        print(f"{sid}: fetch failed, second try in {wait:.0f} s", flush=True)
        time.sleep(wait)
        report["retried"].append(sid)
        fetch(sid, last=True)
    # 3. process what changed; a source whose figures did not change is put back as it was
    for sid in [s for s in report["changed"] if s in saved]:
        interim = ROOT / "data" / "interim" / f"{sid}.json"
        old = interim.read_bytes() if interim.exists() else None
        try:
            ok = _pipeline("process", sid, timeout=PROCESS_TIMEOUT).returncode == 0
        except subprocess.TimeoutExpired:
            ok = False
        if not ok:
            report["failed"][sid] = "process"
        elif old is not None and same_data(json.loads(old), _read(interim)):
            report["unchanged"].append(sid)
        else:
            continue
        del report["changed"][sid]
        _restore(_manifest(sid), saved[sid])
        _restore(interim, old)
        save()
    if report["changed"]:
        # --behind-ok: step 1 already proved the copy rebuilds what is published (a builder that keeps a newer
        # published file, such as embalses, keeps it here too)
        if _pipeline("build", "--behind-ok").returncode != 0:
            report["errors"].append("pipeline build failed")
        elif _pipeline("check").returncode != 0:
            report["errors"].append("pipeline check failed")
    report["finished"] = not report["errors"]
    save()
    return report


def _restore(path: Path, content: bytes | None) -> None:
    if content is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(content)


def _size_at_head(path: str) -> int | None:
    try:
        return int(_git("cat-file", "-s", f"HEAD:{path}").strip())
    except subprocess.CalledProcessError:
        return None


def verdict(report: dict, changes: list[tuple[str, str]], old_sources: list | None, new_sources: list | None,
            sizes: dict[str, tuple[int | None, int | None]], parse_errors: list[str]) -> tuple[bool, list[str]]:
    """(publish, errors). sizes: path -> (bytes at HEAD, bytes now). Errors mean: fail, publish nothing."""
    errs = list(report.get("errors", []))
    if not report.get("finished"):
        errs.append("refrescar did not finish")
    outside = [p for _, p in changes if not p.startswith(PUBLISHED) and not p.startswith(("data/raw/", "data/interim/"))]
    if outside:
        errs.append("files outside web/data and data/reference changed: " + ", ".join(outside[:10]))
    deleted = [p for s, p in changes if "D" in s and p.startswith(PUBLISHED)]
    if deleted:
        errs.append("published files deleted: " + ", ".join(deleted[:10]))
    if old_sources is not None and new_sources is not None:
        old = {e["id"]: e for e in old_sources}
        new = {e["id"]: e for e in new_sources}
        if sorted(old) != sorted(new):
            errs.append(f"sources.json gained or lost sources: +{sorted(set(new) - set(old))} -{sorted(set(old) - set(new))}")
        moved = sorted(i for i in set(old) & set(new) if old[i] != new[i] and i not in report.get("changed", {}))
        if moved:
            errs.append("sources.json changed the entry of sources that were not refreshed: " + ", ".join(moved))
    errs += [f"does not parse: {p}" for p in parse_errors]
    for path, (before, after) in sorted(sizes.items()):
        if before and after is not None and before > SMALL and after < before * (1 - MAX_SHRINK):
            errs.append(f"{path} shrank from {before:,} to {after:,} bytes")
    publish = not errs and bool(report.get("changed")) and any(p.startswith(PUBLISHED) for _, p in changes)
    return publish, errs


def guardia() -> int:
    report = _read(REPORT)
    changes = [(s, p) for s, p in published_changes() if not p.startswith(("data/raw/", "data/interim/", "out/"))]
    try:
        old_sources = json.loads(_git("show", "HEAD:web/data/sources.json"))
    except (subprocess.CalledProcessError, ValueError):
        old_sources = None
    new_sources = _read(ROOT / "web/data/sources.json") or None
    sizes, parse_errors = {}, []
    for s, p in changes:
        f = ROOT / p
        if p.endswith(".json") and f.exists():
            try:
                json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                parse_errors.append(p)
        sizes[p] = (_size_at_head(p), f.stat().st_size if f.exists() else None)
    publish, errs = verdict(report, changes, old_sources, new_sources, sizes, parse_errors)
    for e in errs:
        print(f"guardia: {e}", file=sys.stderr)
    lines = ["## Fuentes semanales", ""]
    for sid, files in report.get("changed", {}).items():
        lines.append(f"- datos nuevos: **{sid}** ({', '.join(files[:5])}{' ...' if len(files) > 5 else ''})")
    for sid, step in report.get("failed", {}).items():
        lines.append(f"- FALLO {step}: **{sid}** (se sigue publicando lo anterior)")
    if report.get("unchanged"):
        lines.append(f"- sin cambios: {', '.join(report['unchanged'])}")
    lines += [f"- ERROR: {e}" for e in errs]
    lines.append(f"- ficheros publicados que cambian: {sum(1 for _, p in changes if p.startswith(PUBLISHED))}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    else:
        print("\n".join(lines), file=sys.stderr)
    print(f"publish={'true' if publish else 'false'}")
    print(f"fuentes={','.join(report.get('changed', {}))}")
    return 1 if errs else 0


def deploy_check(wait: int, sample: int = 6) -> int:
    """Whether hispania.dev serves, byte for byte, the web/data files the last commit changed (a sample of them)."""
    files = [p for p in _git("diff", "--name-only", "HEAD~1", "HEAD", "--", "web/data").split() if p]
    files = sorted(files, key=lambda p: (p != "web/data/sources.json", p))[:sample]
    deadline = time.monotonic() + wait
    while True:
        behind = []
        for p in files:
            want = hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
            url = SITE + p.removeprefix("web/") + f"?check={time.time_ns()}"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hispania.dev deploy-check"}),
                                            timeout=60) as r:
                    got = hashlib.sha256(r.read()).hexdigest()
            except Exception:  # a failed read counts as behind
                got = ""
            if got != want:
                behind.append(p)
        if not behind or time.monotonic() >= deadline:
            break
        time.sleep(30)
    print(f"behind={'true' if behind else 'false'}")
    if behind:
        print("deploy-check: the site does not serve " + ", ".join(behind), file=sys.stderr)
    return 1 if behind and wait else 0


def fallos() -> int:
    report = _read(REPORT)
    failed = report.get("failed", {})
    for sid, step in failed.items():
        twice = " twice" if step == "fetch" and sid in report.get("retried", []) else ""
        print(f"::error::{sid}: {step} failed{twice}; the published data of this source is the previous one")
    for sid in report.get("retried", []):
        if sid not in failed:
            print(f"::notice::{sid}: the first fetch failed, the second one worked")
    return 1 if failed or not report.get("finished") else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("cmd", choices=["lista", "refrescar", "guardia", "deploy-check", "fallos"])
    p.add_argument("--solo", default="", help="only these sources (comma separated), whatever the date")
    p.add_argument("--fecha", help="AAAA-MM-DD instead of today (UTC), to see what a date would refresh")
    p.add_argument("--wait", type=int, default=0)
    p.add_argument("--cache", action="store_true", help="lista: only the sources whose downloads must be copied")
    a = p.parse_args(argv)
    today = dt.date.fromisoformat(a.fecha) if a.fecha else dt.datetime.now(dt.timezone.utc).date()
    only = [s for s in a.solo.split(",") if s] or None
    if a.cmd == "lista":
        names = due(today, only)
        if a.cache:  # the downloads a plain fetch reuses, and the ones builders read
            names = [s for s in names if POLICY[s][0] == "descubre"]
            names += [s for s in BUILD_RAW if s not in names]
        print(",".join(names))
        return 0
    if a.cmd == "refrescar":
        report = refrescar(due(today, only))
        return 0 if report["finished"] else 1
    if a.cmd == "guardia":
        return guardia()
    if a.cmd == "deploy-check":
        return deploy_check(a.wait)
    return fallos()


if __name__ == "__main__":
    sys.exit(main())
