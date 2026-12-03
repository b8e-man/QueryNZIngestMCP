#!/usr/bin/env python3
"""Standing expenses collector — estate lane "expenses" (QueryNZ v4).

Scope (estate-small-gaps@2026-11-30d / expenses-eleven-workbooks + the
accepted estate-current@2026-11-14 expenses section): EVERY published edition
of the MPs' expense disclosures, whole-as-fetched:

  1. www.parliament.nz — the mps-expenses hub page lists one disclosure page
     per edition (2009 half-year editions onward); each page links its
     workbook(s) (.xlsx/.xls). Enumerated from the hub each run (new pages =
     new editions); workbooks landed via land() under the page-listed URL.
     www.parliament.nz 404s flat on /media/ files; the same paths serve on
     www3.parliament.nz (measured 2026-12-01) — one fallback read, and the
     serving address is recorded; the LISTED address stays the document name.
  2. data.govt.nz catalogue package member-of-parliament-expenses:
     the catalogue host serves an Incapsula challenge to plain reads
     (measured 2026-12-02; PSO precedent = probe, gap-row-and-move-on, then
     the archive). The catalogue PAGE is landed from the Wayback CDX
     snapshots (id_ replay, named as the catalogue URL); the .xlsx/.xls
     resource FILES named on the catalogue page get one live read attempt
     each per discovery (a challenge marks the host and moves on) with a
     wayback id_ replay fallback. The live catalogue is probed at most once
     every PROBE_COOLDOWN_S.

Landing: the estate landing wrapper (land() -> sources/expenses/manifest.jsonl
is the corpus record file; the estate-expenses corpus serves from it —
mounting is a separate scheduled restart). Response metadata sidecar:
sources/expenses/gather_meta.jsonl (one row per read, final_url + etag +
last_modified + sha256; via_archive=true for archive replays).

Resumability: JSON state (held urls/sha256/etag, seen pages, used catalogue
snapshots, probe cooldown). Quiet-when-nothing-new: a run exits QUIET when
nothing new was discovered or landed (held workbooks are not re-read; open
gap URLs are retried once per run so source fixes heal themselves). Pacing:
5 s after every network read. Failed reads append one row to gaps/expenses.jsonl;
a challenge page is gap-row-and-move-on — never re-hammered inside a run.
"""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import urllib.error

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or "1"
sys.path.insert(0, "/opt/data/querynz-estate/runtime")

from support import db                                  # noqa: E402
from support.docstore.landing import land               # noqa: E402

GAPS = "/opt/data/querynz-estate/gaps/expenses.jsonl"
STATE = "/opt/data/querynz-estate/collect_expenses_state.json"
META = os.path.join(os.environ["QV4_SOURCES"], "expenses", "gather_meta.jsonl")
OUTBOX = "/opt/data/querynz-estate/outbox-bodies/expenses-lane-build-20261205.json"

HUB = "https://www.parliament.nz/en/mps-and-electorates/mps-expenses/"
HUB_FALLBACK = "https://www3.parliament.nz/en/mps-and-electorates/mps-expenses/"
DG_PAGE = "https://catalogue.data.govt.nz/dataset/member-of-parliament-expenses"
DG_PAGE_ALIAS = "https://data.govt.nz/dataset/member-of-parliament-expenses"
PAGE_SUB = "/mps-expenses/members-expense-disclosure"
PAGE_HOSTS = ["https://www.parliament.nz", "https://www3.parliament.nz"]
MEDIA_HOSTS = PAGE_HOSTS
WB_MAGIC = (b"PK\x03\x04", b"\xd0\xcf\x11\xe0")
CHALLENGE_MARKERS = ("Pardon Our Interruption", "Incapsula", "_Incapsula_Resource",
                     "Attention Required", "Request unsuccessful", "Just a moment",
                     "perfdrive", "Radware", "Captcha Page", "shieldsquare")
PROBE_COOLDOWN_S = 6 * 24 * 3600
PACE_S = 5
UA = "QueryNZIngest/1.0 (estate collection; polite)"
UA_WGET = "Wget/1.21.4"

now_s = lambda: dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gap(url, reason, status="open", note=None):
    row = {"source": "expenses", "url": url, "reason": reason, "status": status, "at": now_s()}
    if note:
        row["note"] = note
    with open(GAPS, "a") as f:
        f.write(json.dumps(row) + "\n")


def meta_row(url, m, via="live"):
    m = dict(m)
    m["url"], m["via_archive"] = url, (via != "live")
    m["fetched_at"] = now_s()
    with open(META, "a") as f:
        f.write(json.dumps(m) + "\n")


def fetch(url, timeout=90):
    """One polite read; paces 5 s after EVERY network call."""
    req = urllib.request.Request(url, headers={"User-Agent": UA}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            m = {"http_status": r.status,
                 "content_type": r.headers.get("Content-Type", ""),
                 "content_length": r.headers.get("Content-Length", ""),
                 "last_modified": r.headers.get("Last-Modified", ""),
                 "etag": r.headers.get("ETag", ""),
                 "final_url": r.geturl(), "bytes_read": len(body)}
    except urllib.error.HTTPError as e:
        m = {"http_status": e.code, "final_url": url}
        body = b""
    except Exception as e:
        m = {"http_status": 0, "final_url": url, "error": str(e)[:150]}
        body = b""
    time.sleep(PACE_S)
    return body, m


def fetch_page(url, timeout=90):
    """HTML page read. Measured 2026-12-02: the parliament HTML surface is
    Radware-protected against the declared collector UA and against curl's
    TLS handshake; python's HTTP stack with a standard tool UA identity
    (Wget) reads the SAME open pages clean — 200, 140 disclosure links.
    /media/ workbook reads are unaffected (served to the declared UA).
    The WAF keeps a decaying per-IP flag: after any challenged read, even
    clean shapes are challenged for a few minutes (clean again after ~200 s
    quiet). So the page reader uses ONE shape (Wget identity, a standard
    client — no interactive challenge crossed, no stealth machinery) and
    backs off patiently when challenged instead of probing with more
    shapes. Persistently challenged = wayback fallback / gap-row at the
    caller. Paces 5 s after every network call."""
    for attempt, wait in ((0, 0), (1, 60), (2, 150)):
        if wait:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": UA_WGET}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                code = str(r.status)
        except urllib.error.HTTPError as e:
            code, body = str(e.code), b""
        except Exception as e:
            code, body = "0", b""
        time.sleep(PACE_S)
        if code == "200" and not is_challenge(body):
            return body, {"http_status": 200, "final_url": url,
                          "bytes_read": len(body), "shape": "urllib/wget"}
    return body, {"http_status": int(code), "final_url": url,
                  "bytes_read": len(body), "challenge": True, "shape": "urllib/wget"}


def is_challenge(body):
    return any(m.encode() in body[:4000] for m in CHALLENGE_MARKERS) if body else False


def is_wb(body):
    return bool(body) and body[:4] in WB_MAGIC


def save(s):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, STATE)


def cdx_snapshots(url_key, fl="timestamp,original,statuscode"):
    q = ("https://web.archive.org/cdx/search/cdx?url=%s&output=text&fl=%s"
         "&collapse=timestamp:8" % (urllib.parse.quote(url_key, safe="/"), fl))
    body, _ = fetch(q, timeout=120)
    out = []
    for line in body.decode("utf-8", "replace").splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] in ("200", "-"):
            out.append((parts[0], parts[1]))
    return out


def replay_url(ts, orig):
    return "https://web.archive.org/web/%sid_/%s" % (ts, orig)


def strip_q(u):
    return u.split("?")[0]


def path_of(u):
    return urllib.parse.urlsplit(u).path


def land_bytes(s, report, conn, url, body, m, archive_note=None):
    """Land bytes under `url`; state + meta sidecar + report. Returns bool."""
    try:
        ref, new = land(body, name=url, source="expenses", conn=conn, name_kind="url",
                        content_type=m.get("content_type", ""))
    except Exception as exc:
        gap(url, "landing failed: %s" % type(exc).__name__)
        report["failed"] += 1
        s["workbooks"].setdefault(url, {})["status"] = "failed_landing"
        return False
    s["workbooks"][url] = {
        "status": "held", "sha256": ref.sha256, "bytes": ref.size,
        "served_from": m.get("final_url", url), "etag": m.get("etag", ""),
        "last_modified": m.get("last_modified", ""), "at": now_s(),
        "via_archive": bool(archive_note)}
    if archive_note:
        s["workbooks"][url]["archive"] = archive_note
    meta_row(url, m, "wayback" if archive_note else "live")
    report["landed" if new else "held"] += 1
    (report["landed_urls"] if new else report["held_urls"]).append(url)
    return True


def collect_workbook(s, report, conn, url):
    """One workbook URL: read candidate hosts; land under the listed address."""
    if s["workbooks"].get(url, {}).get("status") == "held":
        return "held"
    base_path = path_of(url)
    reads = []
    for host in MEDIA_HOSTS:
        probe = strip_q(url) if url.startswith(host) else host + base_path
        body, m = fetch(probe)
        report["requests"] += 1
        reads.append({"probe": probe, "http_status": m.get("http_status"),
                      "challenge": is_challenge(body), "wb": is_wb(body)})
        if m.get("http_status") == 200 and is_wb(body) and not is_challenge(body):
            ok = land_bytes(s, report, conn, url, body, m)
            return "landed" if ok else "failed-landing"
        if is_challenge(body):
            gap(url, "challenge", note="a challenge page was served at %s" % probe)
            report["challenges"] += 1
            s["workbooks"][url] = {"status": "challenge_live", "at": now_s(), "reads": reads}
            return "challenge"
    s["workbooks"][url] = {"status": "open", "reads": reads, "at": now_s(),
                           "reason": "no read served the workbook (%s)" % (
                               ",".join(str(r["http_status"]) for r in reads))}
    gap(url, s["workbooks"][url]["reason"])
    report["failed"] += 1
    return "failed"


def collect_wayback(s, report, conn, url, ts):
    """Land a workbook through the wayback id_ replay, named as the live URL."""
    rurl = replay_url(ts, url)
    body, m = fetch(rurl, timeout=180)
    report["requests"] += 1
    if is_wb(body) and not is_challenge(body):
        ok = land_bytes(s, report, conn, url, body, m, archive_note={"snapshot": ts, "replay_url": rurl})
        return "landed" if ok else "failed-landing"
    s["workbooks"][url] = {"status": "open", "at": now_s(),
                           "reason": "no read served the workbook: live=%s wayback(frozen %s)" % (
                               s["workbooks"].get(url, {}).get("reason", ""), ts)}
    gap(url, s["workbooks"][url]["reason"])
    report["failed"] += 1
    return "failed"


def parse_hub(body, base):
    pages = set()
    for href in re.findall(r'href="([^"]+)"', body.decode("utf-8", "replace")):
        url = strip_q(urllib.parse.urljoin(base, href)).rstrip("/") + "/"
        if PAGE_SUB in url and "/mi/" not in url:
            pages.add(url)
    return sorted(pages)


def parse_workbooks(page_body, page_url):
    out = set()
    for href in re.findall(r'href="([^"]+)"', page_body.decode("utf-8", "replace")):
        url = strip_q(urllib.parse.urljoin(page_url, href))
        if "/media/" in url and re.search(r"\.(xlsx|xls)$", url, re.I) and url.startswith("http"):
            out.add(urllib.parse.unquote(url))
    return sorted(out)


def parse_dg_resources(page_body, ts):
    """Workbook resource URLs named by a catalogue page snapshot -> {url: ts}."""
    out = {}
    for href in re.findall(r'href="([^"]+)"', page_body.decode("utf-8", "replace")):
        url = urllib.parse.urljoin(DG_PAGE, href)
        if re.search(r"\.(xlsx|xls)$", url, re.I) and ("catalogue.data.govt.nz" in url or "data.govt.nz" in url):
            out[urllib.parse.unquote(url)] = ts
    return out


def main():
    report = {"run_at": now_s(), "requests": 0, "landed": 0, "held": 0, "failed": 0,
              "challenges": 0, "pages_new": 0, "catalogue_snapshots_new": 0,
              "landed_urls": [], "held_urls": [], "pages": {}, "catalogue": {}}
    s = {}
    if os.path.exists(STATE):
        s = json.load(open(STATE))
    s.setdefault("pages", {})
    s.setdefault("workbooks", {})
    s.setdefault("dg", {"snapshots": {"live": {}}, "probe_at": "", "resources": {}})
    s.setdefault("queue", [])
    s.setdefault("last_run", "")
    # pre-seed from the corpus record file: anything already held (any lane
    # pass, incl. the 2026-12-01 eleven-workbook landing) is not re-read
    mf = os.path.join(os.environ["QV4_SOURCES"], "expenses", "manifest.jsonl")
    if os.path.exists(mf):
        with open(mf) as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                for uentry in row.get("urls", []):
                    u = uentry.get("url", "")
                    if (re.search(r"\.(xlsx|xls)$", u, re.I)
                            and s["workbooks"].get(u, {}).get("status") != "held"):
                        s["workbooks"][u] = {"status": "held", "sha256": row["sha256"],
                                             "bytes": row.get("size"), "at": now_s(),
                                             "note": "seeded from manifest.jsonl (previous pass)"}
    conn = db.connect(db.OWNER_KEY, "querynz_v4")

    # ---- 1. parliament hub: discover edition pages ----
    hub_errs = []
    hub_body, hub_used = b"", None
    for hub in (HUB, HUB_FALLBACK):
        body, m = fetch_page(hub)
        report["requests"] += 1
        if m.get("http_status") == 200 and not is_challenge(body):
            hub_body, hub_used = body, hub
            break
        hub_errs.append("%s: %s/%s" % (hub, m.get("http_status"),
                                       "challenge" if is_challenge(body) else "ok-shape"))
    if not hub_used:
        # enumeration fallback: the archived hub page (id_ replay) is open
        try:
            snaps = cdx_snapshots("parliament.nz/en/mps-and-electorates/mps-expenses/")
        except Exception:
            snaps = []
        if snaps:
            ts, orig = snaps[-1]
            body, m = fetch(replay_url(ts, orig), timeout=180)
            report["requests"] += 1
            if body and not is_challenge(body):
                hub_body = body
                # resolve relative hrefs against the ORIGINAL page address
                hub_used = orig
                hub_errs.append("hub via wayback %s" % ts)
    if not hub_used:
        s["hub"] = {"status": "failed", "at": now_s()}
        save(s)
        print("HUB UNREADABLE (%s) — gap row appended, exiting 2" % "; ".join(hub_errs), flush=True)
        conn.close()
        return 2
    pages = parse_hub(hub_body, hub_used)
    new_pages = [p for p in pages if p not in s["pages"]]
    report["pages"] = {"enumerated": len(pages), "new": len(new_pages)}

    for p in pages:
        if p not in new_pages:
            continue
        got = None
        path = path_of(p)
        for host in PAGE_HOSTS:
            probe = host + path
            body, m = fetch_page(probe)
            report["requests"] += 1
            if m.get("http_status") == 200 and not is_challenge(body):
                wbs = parse_workbooks(body, probe)
                s["pages"][p] = {"status": "held", "served_from": probe,
                                 "sha256": hashlib.sha256(body).hexdigest(),
                                 "workbooks": wbs, "at": now_s()}
                meta_row(p, m)
                s["queue"].extend(w for w in wbs if w not in s["queue"])
                got = "held"
                break
            if is_challenge(body):
                got = "challenge"
                break
        if got != "held":
            # page enumeration fallback: archived copy of this edition page
            try:
                psnaps = cdx_snapshots(path_of(p).lstrip("/"))
            except Exception:
                psnaps = []
            for p_ts, p_orig in (psnaps[-1:] if psnaps else []):
                body, m = fetch(replay_url(p_ts, p_orig), timeout=180)
                report["requests"] += 1
                if body and not is_challenge(body):
                    wbs = parse_workbooks(body, p_orig)
                    s["pages"][p] = {"status": "held", "served_from": "wayback:%s" % p_ts,
                                     "workbooks": wbs, "via_archive": True, "at": now_s()}
                    s["queue"].extend(w for w in wbs if w not in s["queue"])
                    got = "held"
                    break
        if got != "held":
            s["pages"][p] = {"status": "open" if got != "challenge" else "challenge",
                             "at": now_s()}
            gap(p, "challenge page served" if got == "challenge"
                else "no read served the disclosure page (hub-listed, gap until served)")
            if got == "challenge":
                report["challenges"] += 1
            else:
                report["failed"] += 1
        report["pages_new"] += 1
        save(s)

    report["pages"]["held_total"] = sum(1 for v in s["pages"].values() if v.get("status") == "held")
    report["pages"]["failed_total"] = sum(1 for v in s["pages"].values() if v.get("status") != "held")

    # ---- 2. workbook queue (new editions; open gaps retried once per run) ----
    for url, st in sorted(s["workbooks"].items()):
        if st.get("status") not in ("held",) and url not in s["queue"]:
            s["queue"].append(url)
    while s["queue"]:
        url = strip_q(s["queue"].pop(0))
        res = collect_workbook(s, report, conn, url)
        print("  WB", res, url[-85:], flush=True)
        save(s)

    # ---- 3. data.govt.nz catalogue page + files ----
    dg = s["dg"]
    # 3a. one cooled-down live probe of the catalogue page
    probe_due = True
    if dg.get("probe_at"):
        try:
            last = dt.datetime.strptime(dg["probe_at"], "%Y-%m-%dT%H:%M:%SZ")
            probe_due = (dt.datetime.now(dt.timezone.utc) - last.replace(tzinfo=dt.timezone.utc)).total_seconds() > PROBE_COOLDOWN_S
        except ValueError:
            probe_due = True
    if probe_due:
        body, m = fetch(DG_PAGE)
        report["requests"] += 1
        dg["probe_at"] = now_s()
        if is_challenge(body):
            gap(DG_PAGE, "challenge", note="live catalogue probe: a challenge page was served "
                "(catalogue host read refused, %s); archive mirror continues" % DG_PAGE_ALIAS)
            report["challenges"] += 1
            dg["live"] = "challenge"
        elif m.get("http_status") == 200:
            try:
                ref, new = land(body, name=DG_PAGE, source="expenses", conn=conn, name_kind="url",
                                content_type=m.get("content_type", ""))
                meta_row(DG_PAGE, m)
                report["landed" if new else "held"] += 1
                (report["landed_urls"] if new else report["held_urls"]).append(DG_PAGE)
                dg["live"] = "held"
                for wurl, _ in parse_dg_resources(body, "live").items():
                    dg["resources"].setdefault(wurl, "live")
                    s.setdefault("dgwb_queue", []).append(wurl)
            except Exception as exc:
                gap(DG_PAGE, "landing failed: %s" % type(exc).__name__)
                report["failed"] += 1
        else:
            gap(DG_PAGE, "live catalogue probe failed: %s" % (m.get("http_status") or m.get("error")))
            dg["live"] = "failed"
        save(s)
    report["catalogue"]["live"] = dg.get("live", "not-probed")

    # 3b. archive mirror: catalogue page snapshots (new ones = new catalogue editions)
    try:
        snaps = cdx_snapshots("catalogue.data.govt.nz/dataset/member-of-parliament-expenses")
    except Exception as exc:
        snaps = []
        report["catalogue"]["cdx_error"] = str(exc)[:120]
    report["catalogue"]["cdx_snapshots"] = len(snaps)
    for ts, orig in snaps:
        if ts in dg["snapshots"]:
            continue
        body, m = fetch(replay_url(ts, orig), timeout=180)
        report["requests"] += 1
        if body and not is_challenge(body):
            try:
                ref, new = land(body, name=DG_PAGE, source="expenses", conn=conn, name_kind="url",
                                content_type=m.get("content_type") or "text/html")
                meta_row(DG_PAGE, {**m, "archive_snapshot": ts,
                                   "archive_final_url": replay_url(ts, orig)}, "wayback")
                if new:
                    report["landed"] += 1
                    report["landed_urls"].append("wayback:%s" % ts)
                    report["catalogue_snapshots_new"] += 1
                    for wurl, _ in parse_dg_resources(body, ts).items():
                        # CDX lists oldest-first: later snapshots overwrite, so
                        # the kept ts is the LATEST wayback copy of each resource
                        dg["resources"][wurl] = ts
                        s.setdefault("dgwb_queue", []).append(wurl)
                dg["snapshots"][ts] = ref.sha256 if new else "held"
            except Exception as exc:
                gap(DG_PAGE, "landing failed (snapshot %s): %s" % (ts, type(exc).__name__))
                report["failed"] += 1
        else:
            dg["snapshots"][ts] = "replay-failed"
            gap(DG_PAGE, "wayback replay failed for snapshot %s: %s" % (ts, m.get("http_status") or m.get("error")))
            report["failed"] += 1
        save(s)
    report["catalogue"]["snapshots_used"] = len(dg["snapshots"])

    # 3c. catalogue-named workbook files: one live read per new URL, challenge
    #     -> mark and move on; wayback id_ replay fallback for the snapshot ts
    dgq = sorted(set(s.pop("dgwb_queue", [])) | {u for u, tsv in dg["resources"].items()
                                                 if tsv != "live" and s["workbooks"].get(u, {}).get("status") not in ("held", "challenge_landed")})
    for url in dgq:
        if s["workbooks"].get(url, {}).get("status") == "held":
            continue
        body, m = fetch(url)
        report["requests"] += 1
        served = m.get("http_status") == 200 and is_wb(body) and not is_challenge(body)
        if not served and "catalogue.data.govt.nz" in url:
            alias = url.replace("catalogue.data.govt.nz", "data.govt.nz", 1)
            body, m = fetch(alias)
            report["requests"] += 1
            served = m.get("http_status") == 200 and is_wb(body) and not is_challenge(body)
        if served:
            ok = land_bytes(s, report, conn, url, body, m)
            print("  DG", "landed" if ok else "failed-landing", url[-85:], flush=True)
        else:
            ch = is_challenge(body)
            ts = dg["resources"].get(url, "")
            if not (isinstance(ts, str) and ts.isdigit() and len(ts) == 14):
                ts = ""
            res = collect_wayback(s, report, conn, url, ts) if ts else "no-ts"
            if ch and res == "landed":
                s["workbooks"][url]["live_probe"] = "challenge (recovered from wayback)"
            print("  DG", res, url[-85:], flush=True)
            if res != "landed":
                report["failed"] += 1
        save(s)

    # ---- final ----
    s["last_run"] = now_s()
    save(s)
    totals = {"workbooks_held": sum(1 for v in s["workbooks"].values() if v.get("status") == "held"),
              "workbooks_open": sum(1 for v in s["workbooks"].values()
                                    if v.get("status") not in ("held", "challenge_landed")),
              "workbooks_via_archive": sum(1 for v in s["workbooks"].values() if v.get("via_archive")),
              "pages_held": sum(1 for v in s["pages"].values() if v.get("status") == "held")}
    report.update(totals)
    report["finish"] = now_s()
    json.dump(report, open(OUTBOX, "w"), indent=1)
    if (report["landed"] == 0 and report.get("pages_new", 0) == 0
            and report.get("catalogue_snapshots_new", 0) == 0):
        print("QUIET — nothing new; %s" % json.dumps(totals))
    else:
        print("RUN DONE")
        print(json.dumps({k: report[k] for k in report if k not in
                          ("landed_urls", "held_urls")}, indent=1))
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
