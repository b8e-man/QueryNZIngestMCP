#!/usr/bin/env python3
"""Common Crawl WARC record captures — the CC half of 'every archived copy of
each listing URL, distinct digests only' (ask estate-whitepages-whole@2026-12-07;
Wayback id_ half is directories_captures.py).

Queue: every (url, digest) pair in the corpus's landed cc-rows index documents
(kind=cc-rows; CC index JSON rows carry url, filename (WARC path), offset,
length, digest, timestamp), minus the per-corpus captured-pairs sidecar
state/cc_captured_pairs.json keyed 'url|digest' — nothing fetched twice, the
walk resumes where it stopped. NEWEST-FIRST by capture timestamp (Arthur's
standing preference, 2026-12-07).

Fetch: one Range GET per pair on data.commoncrawl.org (offset/length from the
index row — exactly one gzip member), 5 s floor, one connection at a time,
self-capped per UTC day (purpose 'cc-capture' in the connection log) under the
300/night ceiling. The record's compressed bytes are decompressed, the WARC
record parsed, and the PAYLOAD (the HTTP response body) landed whole as fetched
via land() (kind=cc-capture) with the cc filename/offset/length/digest, the
row's url and timestamp in extra — every version dates itself.

Integrity: the CC index digest is base32 sha1 of the payload; a mismatch is a
failed read (one gap-ledger row, ever) and the pair is marked so it is never
re-fetched. Every failed read (range refused, decompress error, digest
mismatch, non-206) gets exactly one row in gaps/directories.jsonl.
"""
import base64
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

CC_HOST = "data.commoncrawl.org"
NIGHTLY_CEILING = 300   # data.commoncrawl.org reads/night (committed 2026-12-09)


def used_today(purpose="cc-capture"):
    """cc-capture connections already made this UTC day (all lanes share the
    per-night ceiling; the wrapper passes its slice, this clamps the total)."""
    day = dl.now_iso()[:10]
    n = 0
    try:
        with open(dl.CONN_LOG) as f:
            for line in f:
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                if str(row.get("at", "")).startswith(day) and row.get("purpose") == purpose:
                    n += 1
    except FileNotFoundError:
        pass
    return n


def build_queue(corpus):
    """(url, digest, timestamp, filename, offset, length, status, mime) tuples
    from the corpus's landed cc-rows docs, deduped against captured state.
    One representative index row per (url, digest); newest-first."""
    captured = dl.load_state(corpus, "cc_captured_pairs.json", {})  # "url|digest" -> sha/FAIL
    best = {}
    for row in dl.read_manifest(corpus):
        if row.get("kind") != "cc-rows":
            continue
        body = dl.read_doc(corpus, row["file"]).decode("utf-8", "replace")
        for line in body.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                j = json.loads(line)
            except Exception:
                continue
            url = j.get("url")
            digest = j.get("digest")
            if not url or not digest:
                continue
            key = url + "|" + digest
            if key in captured:
                continue
            rec = (url, digest, j.get("timestamp", ""), j.get("filename", ""),
                   int(j.get("offset", 0)), int(j.get("length", 0)),
                   j.get("status", ""), j.get("mime", ""))
            old = best.get(key)
            if old is None or rec[2] > old[2]:
                best[key] = rec
    queue = sorted(best.values(), key=lambda q: q[2], reverse=True)
    return queue, captured


def range_get(url, offset, length, corpus):
    """One polite Range GET, clamped to length+slack so a server that ignores
    Range can never pull a multi-GB WARC into memory. Same politeness shape as
    dl.http_get: wait_turn floor, connection log, one gentle retry."""
    hdrs = {
        "User-Agent": dl.USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
        "Range": "bytes=%d-%d" % (offset, offset + length - 1),
    }
    attempt = 0
    while True:
        attempt += 1
        dl.wait_turn(CC_HOST, floor=dl.FLOOR_SECONDS)
        req = urllib.request.Request(url, headers=hdrs)
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=dl.TIMEOUT) as r:
                # read at most length + small slack; a 200 (Range ignored)
                # would offer far more — never take it
                body = r.read(length + 65536)
                resp = {
                    "ok": True, "status": r.status, "final_url": r.geturl(),
                    "headers": {k.lower(): v for k, v in r.headers.items()},
                    "body": body, "fetched_at": dl.now_iso(),
                    "elapsed_s": round(time.time() - t0, 2), "attempt": attempt,
                }
                dl.log_connection(url, r.status, len(body), "cc-capture", corpus)
                return resp
        except urllib.error.HTTPError as e:
            try:
                body = e.read(65536)
            except Exception:
                body = b""
            dl.log_connection(url, e.code, len(body), "cc-capture", corpus)
            return {"ok": False, "status": e.code, "final_url": url,
                    "headers": {k.lower(): v for k, v in (e.headers or {}).items()},
                    "body": body, "fetched_at": dl.now_iso(),
                    "error": "http-%d" % e.code,
                    "elapsed_s": round(time.time() - t0, 2), "attempt": attempt}
        except Exception as e:
            dl.log_connection(url, 0, 0, "cc-capture", corpus, error=str(e)[:200])
            if attempt < 2 and dl._is_transient(e):
                time.sleep(dl.FLOOR_SECONDS + 5)
                continue
            return {"ok": False, "status": 0, "final_url": url, "headers": {},
                    "body": b"", "fetched_at": dl.now_iso(),
                    "error": str(e)[:200],
                    "elapsed_s": round(time.time() - t0, 2), "attempt": attempt}


def payload_of(raw, url):
    """(payload, content_type) from a decompressed WARC record: strip the WARC
    headers (bounded by the WARC Content-Length — gzip members can carry
    trailing CRLF padding beyond the record), then for a response record strip
    the HTTP response headers (bounded by the HTTP Content-Length). The CC
    index digest is sha1 of exactly that payload."""
    head, rest = raw.split(b"\r\n\r\n", 1)
    warc = {}
    for line in head.split(b"\r\n"):
        if b":" in line:
            k, v = line.split(b":", 1)
            warc[k.decode("latin-1").strip().lower()] = v.decode("latin-1").strip()
    try:
        wlen = int(warc.get("content-length", ""))
    except ValueError:
        wlen = len(rest)
    content = rest[:wlen] if 0 < wlen <= len(rest) else rest
    ct = warc.get("warc-identified-payload-type")
    if warc.get("warc-type", "") == "response" and content[:5].upper().startswith(b"HTTP/"):
        h, payload = content.split(b"\r\n\r\n", 1)
        http_clen = None
        for line in h.split(b"\r\n")[1:]:
            if b":" in line:
                k, v = line.split(b":", 1)
                lk = k.decode("latin-1").strip().lower()
                if lk == "content-type":
                    ct = v.decode("latin-1").strip()
                elif lk == "content-length":
                    try:
                        http_clen = int(v.decode("latin-1").strip())
                    except ValueError:
                        http_clen = None
        if http_clen is not None and 0 <= http_clen <= len(payload):
            payload = payload[:http_clen]
        return payload, ct, warc
    # non-response records (request/metadata): the record content is the payload
    return content, ct, warc


def digest_ok(payload, digest):
    want = digest.split("-")[0].strip().upper()
    got = base64.b32encode(hashlib.sha1(payload).digest()).decode("ascii").rstrip("=")
    return want == got.upper(), got


def main():
    budget = 300
    for a in sys.argv[1:]:
        if a.isdigit():
            budget = int(a)
    # self-cap under the per-night ceiling (all slices share it)
    budget = max(0, min(budget, NIGHTLY_CEILING - used_today()))
    deadline = time.monotonic() + float(os.environ.get("DIR_CC_DEADLINE_S", "2400"))
    if budget == 0:
        return 0
    total = 0
    for corpus in ("whitepages", "yellow"):
        if total >= budget:
            break
        queue, captured = build_queue(corpus)
        print("%s: %d distinct (url,digest) cc-records uncaptured" % (corpus, len(queue)))
        n = 0
        for url, digest, ts, filename, offset, length, status, mime in queue:
            if total >= budget or n >= budget:
                break
            if time.monotonic() > deadline:
                print("cc-capture deadline reached; state saved, resuming next tick")
                dl.save_state(corpus, "cc_captured_pairs.json", captured)
                print("cc-captures done, fetches used: %d" % total)
                return 0
            key = url + "|" + digest
            warc_url = "https://" + CC_HOST + "/" + filename
            r = range_get(warc_url, offset, length, corpus)
            total += 1
            n += 1
            if not r["ok"] or r["status"] not in (200, 206):
                dl.ledger(CC_HOST, warc_url, "http-%s" % r["status"], r["status"],
                          note="cc-capture " + key)
                captured[key] = "FAIL:http-%s" % r["status"]
                continue
            if r["status"] != 206:
                # Range ignored — never spool a whole WARC; treat as failed read
                dl.ledger(CC_HOST, warc_url, "range-not-honoured",
                          r["status"], note="cc-capture " + key)
                captured[key] = "FAIL:range-not-honoured"
                continue
            try:
                raw = gzip.decompress(r["body"])
            except Exception as e:
                dl.ledger(CC_HOST, warc_url, "decompress-error:" + str(e)[:80],
                          206, note="cc-capture " + key)
                captured[key] = "FAIL:decompress"
                continue
            try:
                payload, ct, warc = payload_of(raw, url)
            except Exception as e:
                dl.ledger(CC_HOST, warc_url, "warc-parse-error:" + str(e)[:80],
                          206, note="cc-capture " + key)
                captured[key] = "FAIL:warc-parse"
                continue
            ok, got = digest_ok(payload, digest)
            if not ok:
                dl.ledger(CC_HOST, warc_url,
                          "digest-mismatch want=%s got=%s" % (digest, got),
                          206, note="cc-capture " + key)
                captured[key] = "FAIL:digest-mismatch"
                continue
            resp = {
                "body": payload,
                "status": 200,
                "final_url": url,
                "fetched_at": r["fetched_at"],
                "headers": {
                    "content-type": ct or mime or "application/octet-stream",
                    "content-length": str(len(payload)),
                    "last-modified": None,
                    "etag": None,
                },
            }
            row = dl.land(corpus, "cc-capture", warc_url, resp, {
                "route": "commoncrawl-warc",
                "cc_crawl": (filename.split("/")[1] if "/" in filename else ""),
                "cc_filename": filename,
                "cc_offset": offset,
                "cc_length": length,
                "cc_digest": digest,
                "cc_timestamp": ts,
                "cc_status": status,
                "cc_mime": mime,
                "cc_warc_type": warc.get("warc-type", ""),
                "original": url,
            })
            captured[key] = row.get("sha256", "")
            if not row.get("dedup"):
                print("cc-capture landed %s ts=%s -> %s (%d bytes)"
                      % (url, ts, row.get("sha256"), row.get("size", 0)))
            if total % 20 == 0:
                dl.save_state(corpus, "cc_captured_pairs.json", captured)
        dl.save_state(corpus, "cc_captured_pairs.json", captured)
    print("cc-captures done, fetches used: %d" % total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
