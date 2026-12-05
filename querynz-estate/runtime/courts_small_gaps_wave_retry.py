#!/usr/bin/env python3
"""Weekly small-gaps wave retry (estate-small-gaps@2026-11-30d, courts sections).

Re-attempts each OPEN url in gaps/small_gaps_courts_20261201.jsonl exactly once
per wave (last row per url wins), 5 s pacing, whole-as-fetched, landed through
support.docstore.landing.land under the source mapping courtsofnz/envc ->
"courts", era -> "courts-era". On success appends a ledger row status=closed.
A URL that fails again stays open — never hammered. If the listed (lowercase)
address 404s, the uppercase filename variant is re-checked once, per the
2026-12-03 precedent (courtsofnz republished at UPPERCASE names).
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = "/opt/data/querynz-estate/runtime"
sys.path.insert(0, HERE)
os.environ["QV4_SOURCES"] = "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = "1"

from support import db                                    # noqa: E402
from support.docstore.landing import land, path_for       # noqa: E402

LEDGER = "/opt/data/querynz-estate/gaps/small_gaps_courts_20261201.jsonl"
META = "/opt/data/querynz-estate/sources/courts-era/small_gaps_wave_meta.jsonl"
OUT = "/opt/data/querynz-estate/outbox-bodies/_wave_retry_state.json"
UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
PAUSE_S = 5.0
REFUSED = (403, 429, 503)


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def last_rows():
    last = {}
    with open(LEDGER, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                last[r["url"]] = r
    return last


def append_row(row):
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def append_meta(row):
    os.makedirs(os.path.dirname(META), exist_ok=True)
    with open(META, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            hdr = {"status": r.status, "final_url": r.geturl(),
                   "content_type": r.headers.get("Content-Type"),
                   "content_length": r.headers.get("Content-Length"),
                   "last_modified": r.headers.get("Last-Modified"),
                   "etag": r.headers.get("ETag")}
        return body, hdr, None
    except urllib.error.HTTPError as e:
        return None, {"status": e.code, "final_url": url}, "http:%d" % e.code
    except Exception as e:  # noqa: BLE001
        return None, {}, "transport:%s" % type(e).__name__


def main():
    last = last_rows()
    open_urls = sorted(u for u, r in last.items() if r["status"] == "open")
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    try:
        conn._raw.execute("PRAGMA busy_timeout=30000")
    except Exception:  # noqa: BLE001
        pass

    state = {"attempted": 0, "landed": 0, "already_held": 0, "failed": [],
             "challenge": [], "landed_rows": [], "started": now_iso(),
             "open_in": len(open_urls)}
    for url in open_urls:
        src = "courts-era" if "era.govt.nz" in url else "courts"
        state["attempted"] += 1
        time.sleep(PAUSE_S)
        body, hdr, why = fetch(url)
        used = url
        if body is None and why == "http:404":
            upper = url[::-1].replace("/fdp.", "/FDP.", 1)[::-1] if False else url.replace("-nzera-", "-NZERA-").replace("-nzhc-", "-NZHC-").replace("-nzsc-", "-NZSC-").replace("-nzenvc-", "-NZEnvC-")
            if upper != url:
                time.sleep(PAUSE_S)
                body, hdr, why = fetch(upper)
                if body is not None:
                    used = upper
        if body is None:
            if why and why.startswith("http:4") and hdr.get("status") in REFUSED:
                state["challenge"].append({"url": url, "why": why})
                append_row({"source": last[url]["source"], "url": url,
                            "reason": why, "status": "open", "at": now_iso()})
            else:
                state["failed"].append({"url": url, "why": why})
            state["note"] = "wave re-attempt complete; failures stay open"
            continue
        # challenge check: HTML instead of a PDF
        ct = (hdr.get("content_type") or "").lower()
        if body[:16].lstrip()[:1] != b"%" and "html" in ct:
            state["challenge"].append({"url": url, "why": "html-challenge"})
            append_row({"source": last[url]["source"], "url": url,
                        "reason": "challenge", "status": "open", "at": now_iso()})
            continue
        ref, new = land(body, name=used, source=src, conn=conn,
                        name_kind="url", content_type="application/pdf")
        path = path_for(ref.sha256)
        append_meta({"url": url, "landed_as": used, **hdr,
                     "fetched_at": now_iso(), "sha256": ref.sha256,
                     "content_sha256": ref.content_sha256, "size": ref.size,
                     "file": path})
        append_row({"source": last[url]["source"], "url": url,
                    "reason": "wave re-attempt %s; landed whole-as-fetched at %s (sha256 %s)"
                              % (now_iso()[:10], used, ref.sha256),
                    "status": "closed", "at": now_iso()})
        state["landed"] += 1
        if not new:
            state["already_held"] += 1
        state["landed_rows"].append({"url": url, "landed_as": used,
                                     "sha256": ref.sha256, "size": ref.size,
                                     "new": bool(new)})
    conn.close()
    state["finished"] = now_iso()
    state["still_open"] = state["open_in"] - state["landed"]
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in state.items() if k != "landed_rows"},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
