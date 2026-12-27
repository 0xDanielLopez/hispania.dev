"""Copy of the pipeline's downloads (data/raw) and per-source JSON (data/interim) in a private R2 bucket.

Neither folder is in git (7 GB of downloads, some files are large or not ours to redistribute), but the weekly refresh
(.github/workflows/datos.yml, tools/fuentes_semanal.py) needs them on a GitHub runner: it rebuilds the pages from the
interim of every source, not only of the ones that changed. The bucket is the shared copy between that job and the
machine where sources are added or processed by hand.

  python tools/datos_r2.py subir   [--raw ID,...|--sin-raw|--todo] [--sin-interim] [--manifiestos] [--forzar]
  python tools/datos_r2.py bajar   [--raw ID,...|--sin-raw|--todo] [--sin-interim] [--manifiestos] [--forzar]
  python tools/datos_r2.py estado

subir copies local -> bucket and bajar bucket -> local, only files whose bytes differ. With no --raw/--sin-raw/--todo
they copy what the weekly runner works from: data/interim, every manifest, and the downloads of the sources in
`python tools/fuentes_semanal.py lista --cache` for every date (the ones a plain fetch reuses and the ones builders
read). --todo: every download (7 GB). estado: what subir and bajar would copy.

--manifiestos adds every source's raw/<source>/manifest.json (a few kB each): the catalog builder (sources.json) cites
the downloads of every source from them, also of the sources whose downloads are not copied. The runner needs the
downloads only of the sources whose plain fetch reuses them (POLICY "descubre" in tools/fuentes_semanal.py): a
--force fetch downloads everything again and tells new bytes from old ones by the manifest.

The bucket holds raw/<source>/<file>, interim/<source>.json and index.json: {"files": {key: {"sha256", "bytes"}}}.
A file is copied when its sha256 differs from the other side. Which side is newer comes from web/data/sources.json,
the citation of what is published: `subir` refuses (unless --forzar) when this machine holds a source's downloads
older than the published ones (run `bajar` first), and `bajar` leaves alone (unless --forzar) the files of a source
whose downloads here are newer than the published ones (work not yet published nor uploaded). Nothing is ever
deleted (neither in the bucket nor here): a runner only holds part of the data. Each upload is followed by its entry
in index.json, written with If-Match on its ETag, so two writers at once cannot drop each other's entries (the loser
reads it again and merges); a source's manifest.json goes up after its other files.

Credentials (never in the repo): R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET in the
environment (GitHub secrets in the workflow; ~/.secrets/hispania-r2.env on the machine). Standard library only.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import hmac
import http.client
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FOLDERS = ("raw", "interim")
INDEX_KEY = "index.json"
PUBLISHED = ROOT / "web" / "data" / "sources.json"  # what each published figure cites
CACHE = DATA / "raw" / ".r2-hashes.json"  # sha256 by (size, mtime) so a second run does not re-read 7 GB
EMPTY_SHA = hashlib.sha256(b"").hexdigest()
UNSIGNED = "UNSIGNED-PAYLOAD"
BLOCK = 1 << 20
ATTEMPTS = 6  # waits of 2, 4, 8, 16 and 32 s: with 4 attempts, 14 s of "500 InternalError" stopped the upload of 27-12-2026
PARALLEL = 8  # downloads at once in bajar


# ------------------------------------------------------------------ AWS signature version 4 (what R2's S3 API asks)
def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def quote(s: str) -> str:
    return urllib.parse.quote(s, safe="-_.~")


def safe_key(key: str) -> bool:
    """A key this tool may write to disk: raw/... or interim/..., relative, without '..' or empty parts."""
    parts = key.split("/")
    return parts[0] in FOLDERS and len(parts) > 1 and all(p not in ("", ".", "..") for p in parts) and "\\" not in key


def sign(method: str, host: str, uri: str, query: dict, headers: dict, payload_hash: str, access_key: str,
         secret_key: str, region: str, now: dt.datetime) -> dict:
    """Headers to send, with x-amz-date, x-amz-content-sha256 and Authorization added. `uri` is already encoded."""
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = amz_date[:8]
    h = {k.lower(): str(v).strip() for k, v in headers.items()}
    h.update({"host": host, "x-amz-date": amz_date, "x-amz-content-sha256": payload_hash})
    names = sorted(h)
    canonical = "\n".join([
        method, uri,
        "&".join(f"{quote(k)}={quote(str(v))}" for k, v in sorted(query.items())),
        "".join(f"{k}:{h[k]}\n" for k in names),
        ";".join(names), payload_hash,
    ])
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = _hmac(_hmac(_hmac(_hmac(("AWS4" + secret_key).encode(), day), region), "s3"), "aws4_request")
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    out = {k: v for k, v in h.items() if k != "host"}
    out["Authorization"] = (f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={';'.join(names)}, "
                            f"Signature={signature}")
    return out


class R2Error(RuntimeError):
    def __init__(self, status: int, msg: str):
        super().__init__(f"R2 answered {status}: {msg[:300]}")
        self.status = status


class Bucket:
    """The few S3 calls this needs: get, put (streamed from a file), with retries on network errors and 5xx."""

    def __init__(self, account: str, access_key: str, secret_key: str, bucket: str):
        self.host = f"{account}.r2.cloudflarestorage.com"
        self.access_key, self.secret_key, self.bucket = access_key, secret_key, bucket

    @classmethod
    def from_env(cls) -> "Bucket":
        names = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
        missing = [n for n in names if not os.environ.get(n)]
        if missing:
            sys.exit(f"missing in the environment: {', '.join(missing)} (on the machine: ~/.secrets/hispania-r2.env)")
        return cls(*(os.environ[n] for n in names))

    def _call(self, method: str, key: str, headers: dict | None = None, body=None, payload_hash: str = EMPTY_SHA,
              sink: Path | None = None):
        uri = "/" + quote(self.bucket) + "/" + "/".join(quote(p) for p in key.split("/"))
        for attempt in range(1, ATTEMPTS + 1):
            if hasattr(body, "seek"):
                body.seek(0)
            h = sign(method, self.host, uri, {}, headers or {}, payload_hash, self.access_key, self.secret_key,
                     "auto", dt.datetime.now(dt.timezone.utc))
            conn = http.client.HTTPSConnection(self.host, timeout=300, blocksize=BLOCK)
            try:
                conn.request(method, uri, body=body, headers=h)
                resp = conn.getresponse()
                if resp.status >= 500 and attempt < ATTEMPTS:
                    resp.read()
                    raise ConnectionError(f"{resp.status}")
                if resp.status >= 300:
                    raise R2Error(resp.status, resp.read().decode("utf-8", "replace"))
                if sink is None:
                    return resp.read(), dict(resp.getheaders())
                size = 0
                with open(sink, "wb") as f:
                    while chunk := resp.read(BLOCK):
                        f.write(chunk)
                        size += len(chunk)
                length = resp.getheader("Content-Length")
                if length and length.isdigit() and size != int(length):  # http.client does not notice a cut body
                    raise ConnectionError(f"short read: {size} of {length} bytes")
                return None, dict(resp.getheaders())
            except (ConnectionError, TimeoutError, OSError, http.client.HTTPException) as exc:
                if isinstance(exc, R2Error) or attempt == ATTEMPTS:
                    raise
                time.sleep(2 ** attempt)
            finally:
                conn.close()

    def get_index(self) -> tuple[dict, str | None]:
        """(index, etag); an empty index and None when the bucket has none yet (NoSuchKey; any other 404, such as a
        wrong bucket name, is an error)."""
        try:
            body, headers = self._call("GET", INDEX_KEY)
        except R2Error as exc:
            if exc.status == 404 and "NoSuchKey" in str(exc):
                return {"files": {}}, None
            raise
        etag = {k.lower(): v for k, v in headers.items()}.get("etag")
        index = json.loads(body)
        bad = [k for k in index.get("files", {}) if not safe_key(k)]
        if bad:
            raise RuntimeError(f"index.json has keys outside raw/ and interim/: {bad[:3]}")
        return index, etag

    def put_index(self, index: dict, etag: str | None) -> None:
        """Write the index only if nobody wrote it since `etag` (412 otherwise)."""
        body = json.dumps(index, sort_keys=True, separators=(",", ":")).encode()
        cond = {"If-Match": etag} if etag else {"If-None-Match": "*"}
        self._call("PUT", INDEX_KEY, {"Content-Type": "application/json", "Content-Length": len(body), **cond},
                   body, hashlib.sha256(body).hexdigest())

    def put_file(self, key: str, path: Path) -> None:
        with open(path, "rb") as f:
            self._call("PUT", key, {"Content-Length": path.stat().st_size}, f, UNSIGNED)

    def get_file(self, key: str, path: Path) -> None:
        self._call("GET", key, sink=path)


# ------------------------------------------------------------------ local files and the plan
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(BLOCK):
            h.update(chunk)
    return h.hexdigest()


def local_files(data: Path, raw_ids: list[str] | None, interim: bool, manifests: bool = False) -> dict[str, Path]:
    """Bucket key -> local path. raw_ids None = every folder of data/raw, [] = none; `manifests` adds every
    raw/<source>/manifest.json. Hidden files and *.part stay out."""
    out = {}
    if manifests and (data / "raw").exists():
        for p in sorted((data / "raw").glob("*/manifest.json")):
            out[p.relative_to(data).as_posix()] = p
    roots = []
    if raw_ids is None:
        roots.append(data / "raw")
    else:
        roots += [data / "raw" / i for i in raw_ids]
    if interim:
        roots.append(data / "interim")
    for root in roots:
        if not root.exists():
            continue
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(data)
            if p.is_file() and not any(part.startswith(".") for part in rel.parts) and p.suffix != ".part":
                out[rel.as_posix()] = p
    return out


def wanted(key: str, raw_ids: list[str] | None, interim: bool, manifests: bool = False) -> bool:
    top, _, rest = key.partition("/")
    if top == "interim":
        return interim
    if top == "raw":
        source, _, name = rest.partition("/")
        return raw_ids is None or source in raw_ids or (manifests and name == "manifest.json")
    return False


class Hasher:
    """sha256 of local files, cached by (size, mtime_ns) in data/raw/.r2-hashes.json."""

    def __init__(self, cache: Path):
        self.cache_path = cache
        try:
            self.cache = json.loads(cache.read_text())
        except (OSError, ValueError):
            self.cache = {}

    def __call__(self, key: str, path: Path) -> str:
        st = path.stat()
        stamp = f"{st.st_size}:{st.st_mtime_ns}"
        hit = self.cache.get(key)
        if hit and hit[0] == stamp:
            return hit[1]
        digest = sha256_file(path)
        self.cache[key] = [stamp, digest]
        return digest

    def save(self) -> None:
        if self.cache_path.parent.exists():
            self.cache_path.write_text(json.dumps(self.cache, sort_keys=True))


def _order(key: str) -> tuple:
    """Upload order: downloads, then interim, then each source's manifest.json, so a cut upload never leaves a
    manifest citing bytes the bucket does not hold."""
    return (key.endswith("/manifest.json"), not key.startswith("raw/"), key)


def plan(local: dict[str, str], remote: dict[str, dict], direction: str, raw_ids, interim: bool,
         manifests: bool = False) -> list[str]:
    """Keys to copy. local: key -> sha256; remote: the index's files. Up: local files the bucket lacks or holds
    with another sha256. Down: bucket files (within the selection) missing here or different here."""
    if direction == "subir":
        return sorted((k for k, sha in local.items() if remote.get(k, {}).get("sha256") != sha), key=_order)
    return sorted(k for k, meta in remote.items()
                  if wanted(k, raw_ids, interim, manifests) and local.get(k) != meta["sha256"])


def source_of(key: str) -> str:
    """raw/<id>/... and interim/<id>.json or interim/<id>/... -> <id>."""
    parts = key.split("/")
    return parts[1].removesuffix(".json") if len(parts) > 1 else ""


def compare_published(data: Path, published: Path) -> tuple[set[str], set[str]]:
    """(behind, ahead): sources whose downloads here cite other bytes than web/data/sources.json, retrieved earlier
    (behind: what is published is newer) or later (ahead: work here not yet published)."""
    try:
        entries = json.loads(published.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set(), set()
    behind, ahead = set(), set()
    for entry in entries if isinstance(entries, list) else []:
        sid = entry.get("id") or ""
        try:
            mine = json.loads((data / "raw" / sid / "manifest.json").read_text())
        except (OSError, ValueError):
            continue
        for f in entry.get("files") or []:
            m = mine.get(f.get("file"))
            if not m or m.get("sha256") == f.get("sha256"):
                continue
            (behind if (m.get("retrieved") or "") < (f.get("retrieved") or "") else ahead).add(sid)
    return behind, ahead


def merge_index(base: dict, entries: dict[str, dict]) -> dict:
    files = dict(base.get("files", {}))
    files.update(entries)
    return {"files": files}


def _selection(a) -> tuple[list[str] | None, bool]:
    # --raw "" (no source due today) means none, not all: only a missing --raw selects every download
    raw_ids = [] if a.sin_raw else (None if a.raw is None else [i for i in a.raw.split(",") if i])
    return raw_ids, not a.sin_interim


def _mb(n: int) -> str:
    return f"{n / 1e6:,.1f} MB"


def _hasher(data: Path) -> "Hasher":
    return Hasher(CACHE if data == DATA else data / "raw" / ".r2-hashes.json")


def cmd_subir(bucket: Bucket, raw_ids, interim: bool, data: Path = DATA, manifests: bool = False,
              forzar: bool = False, published: Path = PUBLISHED) -> int:
    behind, _ = compare_published(data, published)
    if behind and not forzar:
        sys.exit("subir: the downloads here are older than the published ones for " + ", ".join(sorted(behind))
                 + ": run `python tools/datos_r2.py bajar` first (or --forzar)")
    paths = local_files(data, raw_ids, interim, manifests)
    hasher = _hasher(data)
    local = {k: hasher(k, p) for k, p in paths.items()}
    hasher.save()
    index, _ = bucket.get_index()
    todo = plan(local, index["files"], "subir", raw_ids, interim)
    total = sum(paths[k].stat().st_size for k in todo)
    print(f"subir: {len(todo)} of {len(local)} files, {_mb(total)}")
    for i, k in enumerate(todo, 1):
        bucket.put_file(k, paths[k])
        _write_index(bucket, {k: {"sha256": local[k], "bytes": paths[k].stat().st_size}})  # each file, at once
        print(f"  [{i}/{len(todo)}] {k} ({_mb(paths[k].stat().st_size)})", flush=True)
    return len(todo)


def _write_index(bucket: Bucket, entries: dict[str, dict]) -> None:
    for _ in range(ATTEMPTS):
        index, etag = bucket.get_index()
        try:
            bucket.put_index(merge_index(index, entries), etag)
            return
        except R2Error as exc:
            if exc.status != 412:
                raise
    raise RuntimeError("index.json kept changing under us: try again")


def cmd_bajar(bucket: Bucket, raw_ids, interim: bool, data: Path = DATA, manifests: bool = False,
              forzar: bool = False, published: Path = PUBLISHED) -> int:
    index, _ = bucket.get_index()
    paths = local_files(data, None if manifests else raw_ids, interim)
    hasher = _hasher(data)
    local = {k: hasher(k, p) for k, p in paths.items()}
    todo = plan(local, index["files"], "bajar", raw_ids, interim, manifests)
    _, ahead = compare_published(data, published)
    kept = sorted({source_of(k) for k in todo if source_of(k) in ahead})
    if kept and not forzar:
        print("bajar: left as they are (newer here than what is published; `subir` them, or --forzar): "
              + ", ".join(kept))
        todo = [k for k in todo if source_of(k) not in ahead]
    print(f"bajar: {len(todo)} files, {_mb(sum(index['files'][k]['bytes'] for k in todo))}")

    def one(k: str) -> str:
        dest = data / k
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        bucket.get_file(k, tmp)
        got = sha256_file(tmp)
        if got != index["files"][k]["sha256"]:
            tmp.unlink()
            raise RuntimeError(f"{k}: sha256 {got[:12]} is not the index's {index['files'][k]['sha256'][:12]}")
        tmp.replace(dest)
        return k

    # one HTTPS connection per file costs a few round trips: several at once (a runner copies about 1,000 files)
    with concurrent.futures.ThreadPoolExecutor(PARALLEL) as pool:
        for i, k in enumerate(pool.map(one, todo), 1):
            hasher(k, data / k)
            print(f"  [{i}/{len(todo)}] {k}", flush=True)
    hasher.save()
    return len(todo)


def cmd_estado(bucket: Bucket, raw_ids=None, manifests: bool = False, data: Path = DATA) -> None:
    index, _ = bucket.get_index()
    paths = local_files(data, raw_ids, True, manifests)
    hasher = _hasher(data)
    local = {k: hasher(k, p) for k, p in paths.items()}
    hasher.save()
    up = plan(local, index["files"], "subir", raw_ids, True)
    down = plan(local, index["files"], "bajar", raw_ids, True, manifests)
    behind, ahead = compare_published(data, PUBLISHED)
    print(f"bucket: {len(index['files'])} files, {_mb(sum(m['bytes'] for m in index['files'].values()))}")
    print(f"here (selection): {len(local)} files")
    print(f"subir would copy {len(up)}: {', '.join(up[:8])}{' ...' if len(up) > 8 else ''}")
    print(f"bajar would copy {len(down)}: {', '.join(down[:8])}{' ...' if len(down) > 8 else ''}")
    print(f"downloads here older than the published ones: {', '.join(sorted(behind)) or 'none'}")
    print(f"downloads here newer than the published ones: {', '.join(sorted(ahead)) or 'none'}")


def runner_raw() -> list[str]:
    """Downloads the weekly runner copies on any date: POLICY "descubre" sources and BUILD_RAW (tools/fuentes_semanal.py)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("fuentes_semanal", Path(__file__).with_name("fuentes_semanal.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    names = [s for s, (mode, _) in mod.POLICY.items() if mode == "descubre"]
    return names + [s for s in mod.BUILD_RAW if s not in names]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("cmd", choices=["subir", "bajar", "estado"])
    p.add_argument("--raw", help="only these sources' downloads (comma separated)")
    p.add_argument("--sin-raw", action="store_true", help="no downloads, only interim")
    p.add_argument("--sin-interim", action="store_true", help="no interim")
    p.add_argument("--manifiestos", action="store_true", help="also every source's raw/<id>/manifest.json")
    p.add_argument("--forzar", action="store_true", help="copy even what looks older than the other side")
    p.add_argument("--todo", action="store_true", help="every download of data/raw, not only what the runner uses")
    a = p.parse_args(argv)
    bucket = Bucket.from_env()
    raw_ids, interim = _selection(a)
    manifests = a.manifiestos
    if raw_ids is None and not a.todo:  # the default: what the weekly runner works from
        raw_ids, manifests = runner_raw(), True
    if a.cmd == "subir":
        cmd_subir(bucket, raw_ids, interim, manifests=manifests, forzar=a.forzar)
    elif a.cmd == "bajar":
        cmd_bajar(bucket, raw_ids, interim, manifests=manifests, forzar=a.forzar)
    else:
        cmd_estado(bucket, raw_ids, manifests)
    return 0


if __name__ == "__main__":
    sys.exit(main())
