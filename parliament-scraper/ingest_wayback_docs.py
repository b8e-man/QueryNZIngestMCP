#!/usr/bin/env python3
"""Parliament Wayback document harvester — INGEST side (chunky single-doc runs).

For ONE url: resolve its snapshot list (self CDX, collapse=timestamp:8),
download snapshots oldest->newest, SKIP nothing during ingest (raw only),
write records to data/wayback_docs/{documents.jsonl,manifest.jsonl}.

Per record (raw capture, transformation is a LATER stage):
  url, doc_type, ts, fetched_at, snapshot_url, path, sha256, bytes,
  html_title, status ('ok' | 'failed: ...')
The raw HTML body lands at data/wayback_docs/pages/{ts}-{slug}.html verbatim
(id_ endpoint = original HTML, no Wayback rewriting).

Self-test mode (--self-test) is the SANDBOX: runs the full ingest pipeline on
a scratch URL in /tmp, prints results, cleans up. Never touches the real
output dir. Run before batching.

Usage:
  ingest_wayback_docs.py URL [URL...]      # ingest these docs' snapshots
  ingest_wayback_docs.py --self-test       # sandbox verification
"""

import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "data", "wayback_docs")
PAGES = os.path.join(OUT, "pages")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"}
CDX = "https://web.archive.org/cdx/search/cdx"

SKIP_TYPES = {"calendar/ical", "alerts/maintenance", "ajax/"}


def doc_type(url):
    path = url.split("://", 1)[-1].split("/", 1)[-1].lower()
    for s in SKIP_TYPES:
        if s in path:
            return "skip"
    for key in ("hansard-debates", "bills-and-laws", "order-paper-questions",
                "daily-progress-in-the-house", "members-of-parliament",
                "mps-expenses", "electorate-profiles", "library-research-papers",
                "features", "topics", "the-week-in-parliament", "get-involved"):
        if key in path:
            return key
    return "other"


def decompress(body):
    """id_ captures preserve original Content-Encoding — analyze inside it."""
    if body[:2] == b"\x1f\x8b":
        import gzip
        try:
            return gzip.decompress(body)
        except Exception:
            return body
    return body


class BudgetExceeded(BaseException):
    """Tick budget exhausted — unwind past `except Exception` handlers."""


def snapshots(url, deadline=None):
    q = urllib.parse.urlencode({
        "url": url, "output": "json", "fl": "timestamp,statuscode",
        "collapse": "timestamp:8", "filter": "statuscode:200", "limit": "200"})
    for i in range(3):
        try:
            to = 60 if not deadline else max(10, min(60, int(deadline - time.time())))
            with urllib.request.urlopen(urllib.request.Request(CDX + "?" + q, headers=UA),
                                        timeout=to) as r:
                data = json.loads(r.read())
            return [row[0] for row in data[1:]]
        except Exception:
            if deadline and time.time() + 13 > deadline:
                raise BudgetExceeded()
            time.sleep(3)
    return None


USE_PROXY = [True]    # ACTIVATED 2026-10-25: Wayback 429-throttles the VPS IP
                      # (rate decayed 432 -> 86 docs/day). Residential rotation
                      # via IPRoyal; fresh session per tick (cron = fresh process).
_PROXY_URL = [None]
_BROKEN = [False]     # proxy infra failure -> fall back to direct for this tick

# Pure tracking params as seen on as-shared links (social/newsletters). The
# page under its CANONICAL address is what Wayback's crawler actually
# captured — URLs with trackers attached are rarely archived as-is, which is
# the root cause of the 2026-11-15 empty-record report: CDX for the as-shared
# address returned only post-2025 challenge stubs, so nothing real could
# ever be saved yet the URL was marked terminal.
TRACK_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term",
                "utm_content", "fbclid", "gclid", "_ga", "ref"}

WB_WEB = CDX.rsplit("/cdx/", 1)[0] + "/web"


def canonical_url(url):
    """Strip pure tracking params (only for the CDX/fetch address; the record
    keeps the original url as its identity)."""
    parts = urllib.parse.urlsplit(url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
         if k.lower() not in TRACK_PARAMS]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))


def _proxy_url():
    """Build the IPRoyal rotating endpoint once per process. Session token is
    random per tick so each cron run exits from a fresh residential IP."""
    if _PROXY_URL[0] is None:
        import base64, secrets, urllib.parse
        cfg = json.load(open("/opt/data/beehive-scraper/proxy.json"))
        user = base64.b64decode(cfg["username_b64"]).decode()
        pw = base64.b64decode(cfg["password_base_b64"]).decode()
        sess = "s" + secrets.token_hex(5)
        pw += "_country-nz_session-" + sess + "_lifetime-30m"
        _PROXY_URL[0] = "http://" + urllib.parse.quote(user, safe="") \
            + ":" + urllib.parse.quote(pw, safe="") + "@geo.iproyal.com:12321"
    return _PROXY_URL[0]


def fetch(url, tries=3, deadline=None):
    """curl-based: urllib gets spurious 429s from web.archive.org where curl
    gets 200 (header/window discrimination, observed 2026-10-22).
    Through the IPRoyal residential rotation unless the proxy infra itself
    fails (then direct for the rest of the tick). deadline bounds every call
    so the 120s cron kill can never fire."""
    import subprocess
    proxy_on = USE_PROXY[0] and not _BROKEN[0]
    attempts = [proxy_on] * tries
    if proxy_on:
        attempts[-1] = False        # last attempt always falls back to direct
    for i, via_proxy in enumerate(attempts):
        if deadline:
            rem = deadline - time.time()
            if rem < 10:
                raise BudgetExceeded()
            mt = str(int(max(15, min(90, rem))))
        else:
            mt = "90"
        cmd = ["curl", "-sf", "--max-time", mt, "-A", UA["User-Agent"]]
        if via_proxy and not _BROKEN[0]:
            cmd += ["-x", _proxy_url()]
        cmd.append(url)
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout
        if r.returncode == 0:
            raise RuntimeError("empty_capture")   # deterministic: never retried
        err = r.stderr.decode()[:100] if r.stderr else f"empty/rc={r.returncode}"
        if r.returncode in (5, 6, 7) and not _BROKEN[0]:
            _BROKEN[0] = True       # proxy infrastructure failure, not throttling
            attempts = [False] * tries
        if i == len(attempts) - 1:
            raise RuntimeError(err)
        if deadline and time.time() + 40 > deadline:
            raise BudgetExceeded()
        time.sleep(30)


def ingest(urls, out_dir=OUT, deadline=None, final_attempt=False):
    pages_dir = os.path.join(out_dir, "pages")
    os.makedirs(pages_dir, exist_ok=True)
    docs_f = os.path.join(out_dir, "documents.jsonl")
    man_f = os.path.join(out_dir, "manifest.jsonl")
    for url in urls:
        if deadline and time.time() > deadline - 8:
            return
        dtype = doc_type(url)
        if dtype == "skip":
            continue
        ts_list = snapshots(url, deadline=deadline)
        if ts_list is None:
            with open(man_f, "a") as f:
                f.write(json.dumps({"url": url, "kind": "cdx-failed",
                                    "ts": datetime.now(timezone.utc).isoformat(
                                        timespec="seconds")}) + "\n")
            continue
        if not ts_list:
            # CDX answered: nothing was ever archived at this address.
            # Land terminal WITH the reason — never an empty record with no
            # explanation (estate-improvements practice 1, 2026-11-15).
            with open(man_f, "a") as f:
                f.write(json.dumps({"url": url, "kind": "doc",
                                    "doc_type": dtype, "snapshots": 0,
                                    "reason": "gone",
                                    "ts": datetime.now(timezone.utc).isoformat(
                                        timespec="seconds")}) + "\n")
            continue
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", url.split("/")[-1])[:60] or "index"
        # newest first: save the LATEST snapshot that holds REAL content.
        # Wayback's own crawler gets Radware-challenged on recent captures
        # (118KB 'Radware Page' stubs) — pre-challenge-era captures are real.
        saved = challenged_any = any_failed = False
        recent_cutoff = "20250101"   # Wayback's crawler gets Radware-stubbed after this
        srt = sorted(ts_list, reverse=True)
        ts_order = [t for t in srt if t < recent_cutoff] + \
                   [t for t in srt if t >= recent_cutoff]
        for ts in ts_order:
            if deadline and time.time() > deadline - 8:
                return   # unmanifested on purpose: retried next tick
            snap = f"https://web.archive.org/web/{ts}id_/{url}"
            rec = {"url": url, "doc_type": dtype, "ts": ts,
                   "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "snapshot_url": snap}
            try:
                body = fetch(snap, deadline=deadline)
                view = decompress(body)
                m = re.search(rb"<title[^>]*>(.*?)</title>", view[:50000], re.S | re.I)
                title = (m.group(1).decode("utf-8", "replace").strip()[:200]
                         if m else "")
                challenged = (title == "Radware Page"
                              or b"validate.perfdrive" in view[:3000]
                              or b"SWUDNSAI" in view[:3000])
                rec.update(sha256=hashlib.sha256(body).hexdigest(),
                           bytes=len(body), html_title=title,
                           content_encoding="gzip" if view is not body else "identity")
                if challenged:
                    challenged_any = True
                    rec["status"] = "challenged_snapshot"   # stub, body not saved
                elif saved:
                    rec["status"] = "skipped_older"         # real but not latest
                else:
                    fname = f"{ts}-{slug}.html"
                    with open(os.path.join(pages_dir, fname), "wb") as f:
                        f.write(body)
                    rec.update(status="ok", path=f"pages/{fname}")
                    saved = True
            except Exception as e:
                any_failed = True
                rec.update(status=f"failed: {str(e)[:100]}")
            with open(docs_f, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            time.sleep(1.2)
            if saved and rec.get("status") == "ok":
                break    # latest real capture stored; older ones not needed raw
        if deadline and time.time() > deadline - 3:
            return   # unmanifested on purpose: retried next tick
        # canonical-address fallback: as-shared URLs (tracking params) are
        # rarely archived as-is; the canonical page often has real
        # pre-challenge captures. Fetch the newest real one into THIS record
        # (url stays the identity; capture_url notes what was fetched).
        if not saved and not (deadline and time.time() > deadline - 35):
            canon = canonical_url(url)
            if canon != url:
                canon_list = snapshots(canon, deadline=deadline)
                for cts in sorted((t for t in (canon_list or [])
                                   if t < recent_cutoff), reverse=True)[:3]:
                    if deadline and time.time() > deadline - 8:
                        break
                    csnap = WB_WEB + "/" + cts + "id_/" + canon
                    try:
                        body = fetch(csnap, deadline=deadline)
                    except Exception:
                        continue
                    view = decompress(body)
                    m = re.search(rb"<title[^>]*>(.*?)</title>",
                                  view[:50000], re.S | re.I)
                    title = (m.group(1).decode("utf-8", "replace").strip()[:200]
                             if m else "")
                    if (title == "Radware Page" or b"validate.perfdrive" in view[:3000]
                            or b"SWUDNSAI" in view[:3000]):
                        continue
                    fname = f"{cts}-canon-{slug}.html"
                    with open(os.path.join(pages_dir, fname), "wb") as f:
                        f.write(body)
                    with open(docs_f, "a") as f:
                        f.write(json.dumps({
                            "url": url, "doc_type": dtype, "ts": cts,
                            "fetched_at": datetime.now(timezone.utc).isoformat(
                                timespec="seconds"),
                            "snapshot_url": csnap,
                            "capture_url": canon,
                            "sha256": hashlib.sha256(body).hexdigest(),
                            "bytes": len(body), "html_title": title,
                            "content_encoding": "gzip" if view is not body else "identity",
                            "status": "ok", "path": f"pages/{fname}",
                        }, ensure_ascii=False) + "\n")
                    saved = True
                    break
        # terminal "doc" only when we proved the outcome; all-throttle passes
        # get "attempt" so a 429 storm can never silently burn a URL.
        # Unreadable outcomes land WITH a reason (practice 1, 2026-11-15):
        # challenged = every archived capture was a challenge stub;
        # blocked    = fetches failed past the retry budget (final attempt).
        reason = None
        if not saved:
            if challenged_any:
                reason = "challenged"
            elif final_attempt:
                reason = "blocked"
        terminal = saved or reason is not None
        mrow = {"url": url,
                "kind": "doc" if terminal else "attempt",
                "doc_type": dtype,
                "snapshots": len(ts_list),
                "ts": datetime.now(timezone.utc).isoformat(
                    timespec="seconds")}
        if reason:
            mrow["reason"] = reason
        with open(man_f, "a") as f:
            f.write(json.dumps(mrow) + "\n")


def reingest(url, out_dir=OUT, deadline=None, held_ts=None, fetch_cap=3):
    """RE-WALK of an already-held address (capture-timestamp ingest identity,
    2026-12-11): land a real capture NEWER than everything held or already
    examined, as an append-only correction (the served record keeps its
    arrival position; only its fields/date/updated_at move — seq is never
    renumbered).

    Identifying a re-walk by (address, capture ts) — not address alone — is
    what unfroze this corpus: under the old per-ADDRESS dedupe a newly
    captured snapshot of a held page could never land (51,354 of 51,448
    queue rows measured already 'held', corpus frozen since 2026-11-26).

    Bounds (a failed read is logged once and moved past; nothing is fetched
    twice):
      - a capture ts already held or already examined is never re-fetched;
      - only the newest `fetch_cap` not-yet-examined captures are tried per
        run; what was examined is recorded in the manifest recheck row so a
        later run never refetches it;
      - challenge stubs and failed fetches write NO documents row — the
        outcome lives in the manifest only (an empty documents.jsonl row
        would append junk to the served corpus).

    Manifest rows written here:
      kind=recheck {url, checked_ts: [...], latest_seen, note?}  — examined,
        nothing landable yet (resume key: `latest_seen` supersedes the
        queue row until the archive captures something newer);
      kind=doc {..., saved_ts: <ts>, checked_ts: [...]}          — landed.
    """
    pages_dir = os.path.join(out_dir, "pages")
    os.makedirs(pages_dir, exist_ok=True)
    docs_f = os.path.join(out_dir, "documents.jsonl")
    man_f = os.path.join(out_dir, "manifest.jsonl")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    held = set(held_ts or ())
    dtype = doc_type(url)
    if dtype == "skip":
        return
    ts_list = snapshots(url, deadline=deadline)
    if ts_list is None:
        with open(man_f, "a") as f:
            f.write(json.dumps({"url": url, "kind": "cdx-failed",
                                "ts": now}) + "\n")
        return
    latest_seen = max(ts_list) if ts_list else ""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", url.split("/")[-1])[:60] or "index"
    checked = []

    def record(kind, **extra):
        row = {"url": url, "kind": kind, "doc_type": dtype,
               "ts": now}
        row.update(extra)
        with open(man_f, "a") as f:
            f.write(json.dumps(row) + "\n")

    if not latest_seen or latest_seen <= (max(held) if held else ""):
        record("recheck", checked_ts=checked, latest_seen=latest_seen,
               note="nothing newer than held")
        return
    # newest-first, skipping anything already held (never fetched twice)
    candidates = [t for t in sorted(ts_list, reverse=True)
                  if t > (max(held) if held else "") and t not in held]
    for ts in candidates:
        if deadline and time.time() > deadline - 8:
            record("recheck", checked_ts=checked, latest_seen=latest_seen,
                   note="budget out mid-recheck; resumes next run")
            return
        if len(checked) >= fetch_cap:
            record("recheck", checked_ts=checked, latest_seen=latest_seen,
                   note="fetch cap reached; the newest captures examined this "
                        "run were not landable")
            return
        snap = f"https://web.archive.org/web/{ts}id_/{url}"
        try:
            body = fetch(snap, deadline=deadline)
        except BudgetExceeded:
            raise
        except Exception:
            checked.append(ts)
            continue
        view = decompress(body)
        m = re.search(rb"<title[^>]*>(.*?)</title>", view[:50000], re.S | re.I)
        title = (m.group(1).decode("utf-8", "replace").strip()[:200]
                 if m else "")
        if (title == "Radware Page" or b"validate.perfdrive" in view[:3000]
                or b"SWUDNSAI" in view[:3000]):
            checked.append(ts)   # a challenge stub: examined, not landable
            continue
        if not view.strip():
            checked.append(ts)   # empty capture: not a usable page
            continue
        fname = f"{ts}-{slug}.html"
        with open(os.path.join(pages_dir, fname), "wb") as f:
            f.write(body)
        with open(docs_f, "a") as f:
            f.write(json.dumps({
                "url": url, "doc_type": dtype, "ts": ts,
                "fetched_at": now,
                "snapshot_url": snap,
                "sha256": hashlib.sha256(body).hexdigest(),
                "bytes": len(body), "html_title": title,
                "content_encoding": "gzip" if view is not body else "identity",
                "status": "ok", "path": f"pages/{fname}",
                "_correction": "1",   # re-landing a held address: correction,
            }, ensure_ascii=False) + "\n")   # never a new arrival position
        record("doc", snapshots=len(ts_list), saved_ts=ts, checked_ts=checked)
        return
    record("recheck", checked_ts=checked, latest_seen=latest_seen,
           note="newest captures examined, none landable")


def self_test():
    """SANDBOX: full pipeline on scratch URLs in /tmp, nothing in the real out."""
    import shutil
    tmp = "/tmp/wb_sandbox"
    shutil.rmtree(tmp, ignore_errors=True)
    urls = [
        # 2020-era captures = real HTML
        ("https://www.parliament.nz/en/mps-and-electorates/"
         "members-of-parliament/goldsmith-paul/", "real"),
        # 2026 captures = Radware challenge stubs -> must be filtered
        ("https://www.parliament.nz/en/mps-and-electorates/"
         "members-of-parliament/goldsmith-paul/Trident/", "challenged"),
    ]
    print("sandbox:", [u.rsplit("/", 2)[-2] for u, _ in urls])
    ingest([u for u, _ in urls], out_dir=tmp)
    docs = os.path.join(tmp, "documents.jsonl")
    if not os.path.exists(docs):
        print("SELF-TEST FAIL: no documents.jsonl")
        return 1
    rows = [json.loads(l) for l in open(docs)]
    ok = [r for r in rows if r["status"] == "ok"]
    stubs = [r for r in rows if r["status"] == "challenged_snapshot"]
    print(f"records: {len(rows)} | ok: {len(ok)} | challenged-filtered: {len(stubs)}")
    for r in rows[:5]:
        print(f"  {r['ts']} {r['status']:20} {r.get('bytes','-')}B "
              f"title={r.get('html_title','')[:40]!r}")
    if not ok:
        print("SELF-TEST FAIL: zero real captures")
        return 1
    body = decompress(open(os.path.join(tmp, ok[0]["path"]), "rb").read())
    checks = {
        "raw_html": b"<html" in body[:2000].lower(),
        "size": len(body) > 5000,
        "real_title": ok[0].get("html_title", "") not in ("", "Radware Page"),
        "no_challenge_markers": b"validate.perfdrive" not in body[:3000],
        # the challenge-era URL may serve a Radware stub (filtered) OR 404
        # now (Wayback purges stub captures) — the contract is: no fake ok.
        "challenge_filtered": any(
            r["status"] != "ok" and r["url"].endswith("Trident/") for r in rows),
    }
    print("checks:", checks)
    if not all(checks.values()):
        print("SELF-TEST FAIL: body sanity")
        return 1
    print("SELF-TEST PASS")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] == "--self-test":
        sys.exit(self_test())
    ingest(sys.argv[1:])
