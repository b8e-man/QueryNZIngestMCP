#!/usr/bin/env python3
"""Shared library for the estate-directories collectors (estate-whitepages,
estate-yellow: whitepages.co.nz, yellow.co.nz, yellowpages.co.nz).

Contract (Arthur's ruling 174, 13 Nov 2026, unchanged):
  - documents land whole as fetched, with whole-as-fetched metadata; NO extraction;
  - a challenge (ycaptcha / Cloudflare) is a FAILED READ: one gap-ledger row,
    never got past, never retried hard;
  - one request at a time per host; 5 s floor between requests to the same host
    (archive politeness floors honoured upward);
  - nothing fetched twice: sha256 digest dedupe across runs per corpus.

Estate row shape written to sources/<corpus>/manifest.jsonl:
  sha256 (as received), url_asked, url_final, fetched_at, http_status,
  content_type, length, last_modified, etag, kind, file, extra.

Connection budget: every real network request appends one row to
  /opt/data/querynz-estate/runtime/directories_connections.jsonl
"""

import errno
import fcntl
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ESTATE = "/opt/data/querynz-estate"
SOURCES = os.path.join(ESTATE, "sources")
GAPS = os.path.join(ESTATE, "gaps", "directories.jsonl")
RUNTIME = os.path.join(ESTATE, "runtime")
CONN_LOG = os.path.join(RUNTIME, "directories_connections.jsonl")
PACE_FILE = os.path.join(RUNTIME, "directories_pace.json")
PACE_LOCK = os.path.join(RUNTIME, "directories_pace.lock")

USER_AGENT = "querynz-estate/1.0 (directories-collector; polite; 1 connection per host; 5s floor)"

FLOOR_SECONDS = 5.0          # 5 s floor between requests to the same host
ARCHIVE_FLOOR_SECONDS = 5.0  # web.archive.org asks ~1 rps; we hold 5 s (honoured upward)
TIMEOUT = 90

CORPORA = {"whitepages": "whitepages", "yellow": "yellow"}
CDX_HOSTS = ["whitepages.co.nz", "yellow.co.nz", "yellowpages.co.nz"]

CDX_FL = "urlkey,timestamp,original,mimetype,statuscode,digest,length"


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_dirs(corpus):
    d = os.path.join(SOURCES, corpus)
    for sub in ("", "docs", "state"):
        os.makedirs(os.path.join(d, sub) if sub else d, exist_ok=True)
    os.makedirs(os.path.join(ESTATE, "gaps"), exist_ok=True)
    os.makedirs(RUNTIME, exist_ok=True)
    return d


def _host_of(url):
    try:
        from urllib.parse import urlsplit
        return urlsplit(url).netloc.lower()
    except Exception:
        return url


def wait_turn(host, floor=None):
    """Block until this host's floor has elapsed since its last request.
    Cross-process safe via a lock file + pace state file."""
    floor = floor if floor is not None else FLOOR_SECONDS
    while True:
        with open(PACE_LOCK, "w") as lk:
            try:
                fcntl.flock(lk, fcntl.LOCK_EX)
            except OSError:
                pass
            try:
                with open(PACE_FILE) as f:
                    pace = json.load(f)
            except Exception:
                pace = {}
            last = float(pace.get(host, 0.0))
            now = time.time()
            remain = floor - (now - last)
            if remain <= 0:
                pace[host] = now
                tmp = PACE_FILE + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(pace, f)
                os.replace(tmp, PACE_FILE)
                return
        time.sleep(max(remain, 0.5))


def log_connection(url, status, nbytes, purpose, corpus=None, error=None):
    row = {"at": now_iso(), "host": _host_of(url), "url": url, "status": status,
           "bytes": nbytes, "purpose": purpose, "corpus": corpus}
    if error:
        row["error"] = error
    with open(CONN_LOG, "a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")


def http_get(url, purpose, corpus=None, floor=None, timeout=TIMEOUT):
    """One polite GET. Returns dict with body bytes + whole-as-fetched metadata.
    Never retries a challenge; at most one gentle retry on network errors."""
    host = _host_of(url)
    if "archive.org" in host:
        floor = max(floor or 0, ARCHIVE_FLOOR_SECONDS)
    attempt = 0
    while True:
        attempt += 1
        wait_turn(host, floor=floor)
        req = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Accept-Encoding": "identity",
        })
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                resp = {
                    "ok": True, "status": r.status, "final_url": r.geturl(),
                    "headers": {k.lower(): v for k, v in r.headers.items()},
                    "body": body, "fetched_at": now_iso(),
                    "elapsed_s": round(time.time() - t0, 2), "attempt": attempt,
                }
                log_connection(url, r.status, len(body), purpose, corpus)
                return resp
        except urllib.error.HTTPError as e:
            try:
                body = e.read()
            except Exception:
                body = b""
            resp = {
                "ok": False, "status": e.code, "final_url": url,
                "headers": {k.lower(): v for k, v in (e.headers or {}).items()},
                "body": body, "fetched_at": now_iso(), "error": "http-%d" % e.code,
                "elapsed_s": round(time.time() - t0, 2), "attempt": attempt,
            }
            log_connection(url, e.code, len(body), purpose, corpus)
            return resp
        except Exception as e:
            log_connection(url, 0, 0, purpose, corpus, error=str(e)[:200])
            if attempt < 2 and _is_transient(e):
                time.sleep(FLOOR_SECONDS + 5)
                continue
            return {"ok": False, "status": 0, "final_url": url, "headers": {},
                    "body": b"", "fetched_at": now_iso(), "error": str(e)[:200],
                    "elapsed_s": round(time.time() - t0, 2), "attempt": attempt}


def _is_transient(e):
    s = str(e).lower()
    return any(k in s for k in ("timed out", "timeout", "reset", "temporarily",
                                "connection", "incomplete"))


def looks_challenged(resp):
    """Challenge detection per the contract: ycaptcha redirect, Cloudflare
    interstitial. A challenged read is a failed read."""
    fin = (resp.get("final_url") or "").lower()
    if "/ycaptcha" in fin:
        return "ycaptcha-redirect"
    head = resp.get("body", b"")[:8192].lower()
    if b"/ycaptcha" in head:
        return "ycaptcha-in-body"
    if resp.get("status") in (403, 503, 429, 506):
        if (b"cloudflare" in head or b"attention required" in head
                or b"cf-chl" in head or b"just a moment" in head
                or b"challenge-platform" in head):
            return "cloudflare-challenge"
    if b"just a moment..." in head or b"attention required" in head:
        return "cloudflare-challenge"
    return None


_EXT = {
    "application/xml": "xml", "text/xml": "xml",
    "application/xhtml+xml": "html", "text/html": "html",
    "text/plain": "txt", "application/json": "json",
    "application/gzip": "gz", "application/x-gzip": "gz",
    "application/pdf": "pdf", "application/warc": "warc",
}


def _ext_for(content_type, url):
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct in _EXT:
        return _EXT[ct]
    low = url.lower()
    for cand in (".xml.gz", ".xml", ".html", ".txt", ".json", ".gz"):
        if low.endswith(cand):
            return cand.lstrip(".")
    return "bin"


def _seen_path(corpus):
    return os.path.join(SOURCES, corpus, "state", "seen_digests.json")


def load_seen(corpus):
    try:
        with open(_seen_path(corpus)) as f:
            return json.load(f)
    except Exception:
        return {}


def save_seen(corpus, seen):
    ensure_dirs(corpus)
    tmp = _seen_path(corpus) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(seen, f)
    os.replace(tmp, _seen_path(corpus))


def land(corpus, kind, url_asked, resp, extra=None):
    """Land a document whole as fetched + append the estate manifest row.
    Digest dedupe: a repeat sha256 is NOT re-fetched and NOT re-landed.
    Returns the manifest row, or {"dedup": True, "sha256": ...}."""
    ensure_dirs(corpus)
    body = resp["body"]
    sha = hashlib.sha256(body).hexdigest()
    seen = load_seen(corpus)
    if sha in seen:
        return {"dedup": True, "sha256": sha, "file": seen[sha]}
    ct = resp["headers"].get("content-type")
    ext = _ext_for(ct, resp.get("final_url") or url_asked)
    fname = sha + "." + ext
    fpath = os.path.join(SOURCES, corpus, "docs", fname)
    with open(fpath, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    row = {
        "sha256": sha,
        "size": len(body),
        "kind": kind,
        "url_asked": url_asked,
        "url_final": resp.get("final_url"),
        "fetched_at": resp.get("fetched_at"),
        "http_status": resp.get("status"),
        "content_type": ct,
        "length": resp["headers"].get("content-length"),
        "last_modified": resp["headers"].get("last-modified"),
        "etag": resp["headers"].get("etag"),
        "file": "docs/" + fname,
        "extra": extra or {},
    }
    with open(os.path.join(SOURCES, corpus, "manifest.jsonl"), "a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    seen[sha] = "docs/" + fname
    save_seen(corpus, seen)
    return row


def ledger(source, url, reason, status, note=None):
    """One failed-read row. Never retried hard by callers."""
    ensure_dirs("whitepages")
    row = {"source": source, "url": url, "reason": reason,
           "status": status, "at": now_iso()}
    if note:
        row["note"] = note
    with open(GAPS, "a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return row


def state_path(corpus, name):
    ensure_dirs(corpus)
    return os.path.join(SOURCES, corpus, "state", name)


def load_state(corpus, name, default):
    try:
        with open(state_path(corpus, name)) as f:
            return json.load(f)
    except Exception:
        return default


def save_state(corpus, name, obj):
    p = state_path(corpus, name)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    os.replace(tmp, p)


def read_manifest(corpus):
    p = os.path.join(SOURCES, corpus, "manifest.jsonl")
    rows = []
    if os.path.exists(p):
        with open(p) as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def manifest_path(corpus):
    ensure_dirs(corpus)
    return os.path.join(SOURCES, corpus, "manifest.jsonl")


def read_doc(corpus, rel):
    with open(os.path.join(SOURCES, corpus, rel), "rb") as f:
        return f.read()
