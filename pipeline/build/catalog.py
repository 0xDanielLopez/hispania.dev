"""sources.json – the Almanac's bibliography, generated from the registry + manifests.

Each source cites only the raw files its latest process() used (interim "files"),
or every manifest entry if it did not say.

A source keeps its entry of the published web/data/sources.json when this machine has nothing of it (no interim and no
manifest): the weekly embalses workflow runs on a machine with no data/, so every other source keeps its entry. When the
published entry cites the same files downloaded later than the local cache, it keeps the published vintage and files
(with the title, licence... of the code): a laptop whose cached bulletin is older than the one the workflow published
does not undo that workflow's citation. Any other difference (other files) is the local entry's.

A file with the bytes already published keeps its published download time: downloading the same file again is not news,
and a copy of data/ that only differs in that time must rebuild the same sources.json (the weekly refresh stops when it
does not: run of 29-12-2026, embalses downloaded again by hand three minutes after the workflow).
"""

import json

from ..core.fetch import read_manifest
from ..core.store import WEB_DATA, load_interim_payload, write_web
from ..sources import SOURCES, ide_sevilla

REQUIRES: list[str] = []
PRODUCES = ["sources.json"]
RUN_LAST = True
# libraries (not in the source registry: read by a builder, not by `pipeline fetch`) whose raw files a web data file cites
LIBRARIES = [ide_sevilla.LANES_INFO, ide_sevilla.PARKING_INFO]  # web/data/ciudad/<code>.json


def newest(entry: dict) -> str:
    """The latest `retrieved` among the files an entry cites ("" when it cites none)."""
    return max((f.get("retrieved") or "" for f in entry.get("files") or []), default="")


def _names(entry: dict) -> list:
    return [f.get("file") for f in entry.get("files") or []]


def same_bytes_same_date(files: list, prev: list) -> list:
    """`files` with the published `retrieved` on every one whose bytes (sha256) are the published ones."""
    dates = {(f.get("file"), f["sha256"]): f["retrieved"] for f in prev if f.get("sha256") and f.get("retrieved")}
    return [{**f, "retrieved": dates.get((f.get("file"), f.get("sha256")), f.get("retrieved"))} for f in files]


def published() -> dict:
    try:
        return {e["id"]: e for e in json.loads((WEB_DATA / "sources.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def build() -> None:
    old = published()
    out, kept = [], []
    for info in [s.info for s in SOURCES] + LIBRARIES:
        entry = source_entry(info)
        prev = old.get(info.id)
        if prev is not None and entry is None:
            entry = prev
            kept.append(info.id)
        elif prev is not None and _names(prev) == _names(entry) and newest(prev) > newest(entry):
            entry = {**entry, "vintage": prev.get("vintage"), "files": prev["files"]}
            kept.append(info.id)
        elif prev is not None and entry.get("files"):
            entry = {**entry, "files": same_bytes_same_date(entry["files"], prev.get("files") or [])}
        out.append(entry if entry is not None else source_entry(info, empty=True))
    if kept:
        print(f"    kept {len(kept)} published citations (nothing local, or the same files downloaded later): {', '.join(kept[:6])}"
              + (" ..." if len(kept) > 6 else ""))
    write_web("sources.json", out)


def source_entry(info, empty: bool = False) -> dict | None:
    """The entry of one source from the local interim and manifest; None when this machine has neither (unless `empty`:
    then the entry with no vintage and no files, as before)."""
    try:
        payload = load_interim_payload(info.id)
    except FileNotFoundError:
        payload = {}
    manifest = read_manifest(info.id)
    if not payload and not manifest and not empty:
        return None
    used = payload.get("files")  # raw files the latest process() said it used, else cite them all
    names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
    if used is not None and len(names) < len(used):
        print(f"    ! {info.id}: {len(used) - len(names)} used file(s) missing from manifest")
    files = [
        {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
        for name in names
        for m in [manifest[name]]
    ]
    return {**info.to_dict(), "vintage": payload.get("vintage"), "files": files}
