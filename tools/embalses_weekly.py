"""Guard and deploy check of the weekly embalses refresh (.github/workflows/embalses.yml).

`python tools/embalses_weekly.py guard`, after `fetch miteco_embalses --force`, `process miteco_embalses` and
`build embalses capas catalog --force`: compares the rebuilt files with the committed ones (git HEAD) and prints
`publish=true|false` and `week=<date>` for $GITHUB_OUTPUT; the reasons go to stderr. Exit 1 (nothing is committed)
when anything looks wrong:
- a changed file other than web/data/embalses.json, capas.json and sources.json;
- sources.json: the list of sources changed, an entry other than miteco_embalses changed, or that entry does not cite
  exactly the service answer of the published week;
- capas.json: anything changed besides the reservoirs count, or that count is not the number of reservoirs;
- the week went back, is after today (UTC) or is more than MAX_AGE_DAYS old (the service stopped advancing);
- more than MAX_ID_CHANGES reservoirs appeared or went, or more than that many rows were left out (a cut answer);
- the national capacity moved more than 2 %, or the stored water more than 10 % of the capacity, or it is 0;
- the builder's own check of embalses.json fails.
Same week and same content as the committed file: publish=false, no error. Same week with other figures (MITECO
corrected its provisional data): publish=true.

`python tools/embalses_weekly.py deploy-check [--wait SECONDS]`: whether the site serves the embalses.json of
origin/main (prints `behind=true|false`); with --wait, polls until it does and exits 1 if it never does.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ("web/data/embalses.json", "web/data/capas.json", "web/data/sources.json")
SOURCE_ID = "miteco_embalses"
RAW_FILE = "embalses_mapa.json"
MAX_AGE_DAYS = 10
MAX_ID_CHANGES = 3
MAX_CAPACITY_CHANGE = 0.02
MAX_STORED_CHANGE = 0.10  # of the capacity
SITE = "https://hispania.dev/"  # public address since 17-12-2026 (github.io still serves the same files)


def _without_reservoirs(capas: dict) -> dict:
    out = json.loads(json.dumps(capas))
    out.get("layers", {}).pop("reservoirs", None)
    return out


def verdict(old_emb: dict, new_emb: dict, old_src: list, new_src: list, old_capas: dict, new_capas: dict,
            changed: list[str], today: str, check_fails: list[str]) -> tuple[bool, list[str]]:
    """(publish, errors). Errors mean: fail the run, commit nothing."""
    errs = []
    extra = sorted(set(changed) - set(FILES))
    if extra:
        errs.append(f"files outside the embalses layer changed: {', '.join(extra)}")
    ow, nw = old_emb["meta"]["week"], new_emb["meta"]["week"]
    age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(nw)).days
    if nw < ow:
        errs.append(f"the week went back: {nw} < {ow}")
    if age < 0:
        errs.append(f"the week {nw} is after today ({today})")
    if age > MAX_AGE_DAYS:
        errs.append(f"the bulletin of {nw} is {age} days old: the service stopped advancing")
    old_ids, new_ids = {i[0] for i in old_emb["items"]}, {i[0] for i in new_emb["items"]}
    gone, came = len(old_ids - new_ids), len(new_ids - old_ids)
    if gone > MAX_ID_CHANGES or came > MAX_ID_CHANGES:
        errs.append(f"reservoirs: {gone} went and {came} appeared (more than {MAX_ID_CHANGES}): check the answer by hand")
    ot, nt = old_emb["meta"]["totals"], new_emb["meta"]["totals"]
    if nt.get("left_out", 0) > MAX_ID_CHANGES:
        errs.append(f"{nt['left_out']} rows of the service left out")
    if not nt["stored"] > 0:
        errs.append("no stored water in the whole bulletin")
    if abs(nt["capacity"] - ot["capacity"]) > MAX_CAPACITY_CHANGE * ot["capacity"]:
        errs.append(f"capacity {ot['capacity']} -> {nt['capacity']} hm3: more than {MAX_CAPACITY_CHANGE:.0%}")
    if abs(nt["stored"] - ot["stored"]) > MAX_STORED_CHANGE * ot["capacity"]:
        errs.append(f"stored {ot['stored']} -> {nt['stored']} hm3: more than {MAX_STORED_CHANGE:.0%} of the capacity")
    errs += [f"embalses check: {m}" for m in check_fails]
    if _without_reservoirs(old_capas) != _without_reservoirs(new_capas):
        errs.append("capas.json: something besides the reservoirs count changed")
    if (new_capas.get("layers", {}).get("reservoirs") or {}).get("count") != len(new_emb["items"]):
        errs.append("capas.json: the reservoirs count is not the number of reservoirs")
    if [e.get("id") for e in old_src] != [e.get("id") for e in new_src]:
        errs.append("sources.json: the list of sources changed")
    else:
        other = [o["id"] for o, n in zip(old_src, new_src) if o != n and o["id"] != SOURCE_ID]
        if other:
            errs.append(f"sources.json: entries other than {SOURCE_ID} changed: {', '.join(other[:5])}")
        mine = next(e for e in new_src if e["id"] == SOURCE_ID)
        if [f.get("file") for f in mine.get("files") or []] != [RAW_FILE] or nw not in (mine.get("vintage") or ""):
            errs.append(f"sources.json: the {SOURCE_ID} entry does not cite {RAW_FILE} of the week {nw}")
    same = nw == ow and old_emb["items"] == new_emb["items"] and ot == nt
    return (not errs and not same), errs


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def guard() -> int:
    sys.path.insert(0, str(ROOT))
    from pipeline.build import embalses

    head = lambda p: json.loads(_git("show", f"HEAD:{p}"))  # noqa: E731
    disk = lambda p: json.loads((ROOT / p).read_text(encoding="utf-8"))  # noqa: E731
    changed = [line[3:] for line in _git("status", "--porcelain", "--untracked-files=all").splitlines()]
    fails = [m for s, m in embalses.check(ROOT / "web" / "data") if s == "FAIL"]
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    old_emb, new_emb = head(FILES[0]), disk(FILES[0])
    publish, errs = verdict(old_emb, new_emb, head(FILES[2]), disk(FILES[2]), head(FILES[1]), disk(FILES[1]),
                            changed, today, fails)
    from pipeline.core.store import load_interim_payload
    answered = load_interim_payload(SOURCE_ID)["data"]["week"]
    if answered < old_emb["meta"]["week"]:  # the builder kept the committed file, so verdict() saw no change of week
        publish, errs = False, [f"the service answered an older week ({answered}) than the committed one"] + errs
    for e in errs:
        print("ERROR " + e, file=sys.stderr)
    t = new_emb["meta"]["totals"]
    print(f"embalses: week {new_emb['meta']['week']} ({t['count']} reservoirs, {t['stored']} of {t['capacity']} hm3), "
          f"committed {old_emb['meta']['week']}: " + ("FAIL" if errs else "publish" if publish else "nothing new"),
          file=sys.stderr)
    print(f"publish={'true' if publish else 'false'}")
    print(f"week={new_emb['meta']['week']}")
    return 1 if errs else 0


def deploy_check(wait: int) -> int:
    _git("fetch", "-q", "origin", "main")
    want = _git("show", f"origin/main:{FILES[0]}").encode("utf-8")
    deadline = time.monotonic() + wait
    while True:
        url = f"{SITE}data/embalses.json?check={time.time_ns()}"  # a new query each time: past any cached copy
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "embalses-weekly"}), timeout=30) as r:
                live = r.read()
        except Exception as exc:  # any failed read counts as behind: deploy and look again
            live = b""
            print(f"deploy-check: {exc!r}", file=sys.stderr)
        behind = live.strip() != want.strip()
        if not behind or time.monotonic() >= deadline:
            break
        time.sleep(30)
    print(f"behind={'true' if behind else 'false'}")
    print(f"deploy-check: the site {'does not serve' if behind else 'serves'} the embalses.json of origin/main", file=sys.stderr)
    return 1 if behind and wait else 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "guard":
        sys.exit(guard())
    if cmd == "deploy-check":
        sys.exit(deploy_check(int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[2] == "--wait" else 0))
    sys.exit("usage: embalses_weekly.py guard | deploy-check [--wait SECONDS]")
