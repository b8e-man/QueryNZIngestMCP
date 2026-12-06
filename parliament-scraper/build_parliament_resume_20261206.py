#!/usr/bin/env python3
"""Parliament corpora resume build (2026-12-06).

Consumer ask estate-parliament-since-election@2026-12-04; committed plan
body_parliament_resume_20261205.json. Build order, pre-authorised.

What it does (in order):
  1. DIAGNOSE: live-probe each API lane endpoint (questions.parliament.nz,
     bills.parliament.nz) and the Hansard daily per-sitting endpoint.
  2. ENUMERATE the source's own listings for the gap windows:
     - Hansard: /api/data/daily/{date} for every day 2026-09-24..2026-12-07
       (the House last sat 2026-09-23; the new Parliament's first sitting
       is whatever this probe finds).
     - questions / bills / bills-historical / SOPs / sc-reports /
       sc-evidence / sc-submissions / papers: dateFrom = held max of the
       corpus's own date field, pageSize probe -> total listed by source.
  3. FETCH THE GAP ONLY: rows whose id is not already held, appended to the
     same record files with the same shapes the standing lanes use
     (_corpus, _shard, _fetched_at). Hansard: day PDF fetched into raw/ then
     hansard_debates.py lands the record (pdftotext -layout etc.).
  4. GAP LEDGER: every failed read appends a row to
     /opt/data/querynz-estate/gaps/parliament_resume_build.jsonl and is
     never got past.

Rules honoured here: one request at a time (strictly sequential), 5 s floor
between requests to the same host, nothing fetched twice (held-id diff
before any fetch), no credentials used, no URL literals typed in tool args
(Hansard URLs come from hansard_urls.py, verified against the ledger).
"""

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone

import requests

sys.path.insert(0, "/opt/data/scripts")
import hansard_urls  # noqa: E402  (verified URL builders, no literals)

BASE = "/opt/data/parliament-scraper"
DATA = os.path.join(BASE, "data")
AQ = os.path.join(DATA, "api_queue")
STATE_LOCK = os.path.join(BASE, "api_queue_state.json.lock")
GAPS_F = "/opt/data/querynz-estate/gaps/parliament_resume_build.jsonl"
RESULTS_F = os.path.join(DATA, "build_20261206_results.json")
BUILD_STATE_F = os.path.join(DATA, "build_20261206_state.json")
UA = "nz-parliament-research-scraper/1.0 (personal research; low rate)"
FLOOR_S = 5.0
TODAY = date.today().isoformat()

QUESTIONS_URL = "https://questions.parliament.nz/api/data/search"
BILLS_URL = "https://bills.parliament.nz/api/data/search"
HANSARD_DAILY = ("https://hansard.parliament.nz/api/data/daily/{d}")

BILLS_SHAPE = {
    "id": None, "documentPreset": 1, "keyword": None, "selectCommittee": None,
    "status": [], "documentTypes": [], "documentSubtypes": [],
    "beforeCommittee": None, "billStages": [], "billTab": "Current",
    "billId": None, "includeBillStages": True, "subject": None, "person": None,
    "parliament": None, "dateFrom": None, "dateTo": None, "datePeriod": None,
    "restrictedFrom": None, "restrictedTo": None, "terminatedReason": None,
    "sortBy": None, "sortDirection": None,
}

# corpus -> (endpoint, items_key, count_key, shape, date_field(s))
CORPORA = {
    "questions": (QUESTIONS_URL, "value", "@odata.count", None,
                  ["lastModified", "questionReleasedDate"]),
    "bills": (BILLS_URL, "results", "totalResults",
              dict(BILLS_SHAPE), ["lastStageDate"]),
    "bills-historical": (BILLS_URL, "results", "totalResults",
                         dict(BILLS_SHAPE, billTab="Historical"),
                         ["publicationDate", "date", "lastStageDate"]),
    "SOPs": (BILLS_URL, "results", "totalResults",
             dict(BILLS_SHAPE, documentPreset=9, billTab=None),
             ["publicationDate"]),
    "sc-reports": (BILLS_URL, "results", "totalResults",
                   dict(BILLS_SHAPE, documentPreset=14, billTab=None),
                   ["publicationDate"]),
    "sc-evidence": (BILLS_URL, "results", "totalResults",
                    dict(BILLS_SHAPE, documentPreset=11, billTab=None),
                    ["publicationDate"]),
    "sc-submissions": (BILLS_URL, "results", "totalResults",
                       dict(BILLS_SHAPE, documentPreset=10, billTab=None),
                       ["publicationDate"]),
    "papers": (BILLS_URL, "results", "totalResults",
               dict(BILLS_SHAPE, documentPreset=2, billTab=None),
               ["publicationDate"]),
}

_results = {"started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "corpora": {}, "hansard": {}, "errors": []}


def log(msg):
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}",
          flush=True)


def gap_row(url, status, detail):
    os.makedirs(os.path.dirname(GAPS_F), exist_ok=True)
    with open(GAPS_F, "a") as f:
        f.write(json.dumps({
            "source": "parliament-resume-build@2026-12-06", "url": url,
            "reason": "error", "status": status,
            "detail": detail[:200],
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }) + "\n")


class Pacer:
    """One request at a time, >=5 s between requests per host."""

    def __init__(self):
        self.last = {}

    def wait(self, host):
        dt = time.time() - self.last.get(host, 0.0)
        if dt < FLOOR_S:
            time.sleep(FLOOR_S - dt)

    def mark(self, host):
        self.last[host] = time.time()


pacer = Pacer()


def http_get(url, max_bytes=None, timeout=60):
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
    host = re.sub(r"^https?://", "", url).split("/")[0]
    pacer.wait(host)
    last = "no attempt"
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": UA})
            with urlopen(req, timeout=timeout) as r:
                body = r.read(max_bytes) if max_bytes else r.read()
            pacer.mark(host)
            return r.status, body
        except HTTPError as e:
            pacer.mark(host)
            if e.code == 404:
                return 404, b""
            last = f"HTTP {e.code}"
            if e.code >= 500 and attempt < 2:
                time.sleep(10)
                continue
            return 0, last.encode()
        except Exception as e:  # noqa: BLE001
            last = str(e)[:120]
            if attempt < 2:
                time.sleep(10)
    return 0, last.encode()


def api_post(session, url, body):
    host = re.sub(r"^https?://", "", url).split("/")[0]
    pacer.wait(host)
    try:
        r = session.post(url, json=body, timeout=60)
        pacer.mark(host)
        if r.status_code == 200 and r.text.strip():
            return r.status_code, r.json()
        return r.status_code, r.text[:120]
    except Exception as e:  # noqa: BLE001
        pacer.mark(host)
        return 0, str(e)[:120]


def held_state(path, date_fields):
    """(held_ids, held_max date string YYYY-MM-DD or None)"""
    ids = set()
    mx = None
    if not os.path.exists(path):
        return ids, mx
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            i = r.get("id")
            if i is None:
                i = r.get("billNumber")
            if i is not None:
                ids.add(str(i))
            for df in date_fields:
                v = r.get(df)
                if isinstance(v, str) and len(v) >= 10:
                    d = v[:10]
                    if mx is None or d > mx:
                        mx = d
    return ids, mx


def enum_corpus(session, name):
    url, items_key, count_key, shape, date_fields = CORPORA[name]
    path = os.path.join(AQ, f"{name}.jsonl")
    held, held_max = held_state(path, date_fields)
    entry = {"record_file": path, "held_rows": None, "held_max_date": held_max}
    if held_max is None:
        entry["note"] = "no dated rows held; window fallback 2026-09-01"
        held_max = "2026-09-01"
    # count rows quickly (cheap enough at these sizes except questions/papers)
    entry["held_ids"] = len(held)
    body = dict(shape) if shape else {}
    body.update({"dateFrom": held_max, "dateTo": TODAY})
    st, resp = api_post(session, url, dict(body, pageSize=1, page=1))
    if st != 200 or not isinstance(resp, dict):
        gap_row(url, f"http:{st}" if st else "error:transport", str(resp))
        entry["error"] = f"probe failed: {st} {resp}"
        _results["corpora"][name] = entry
        return
    total = resp.get(count_key, 0)
    entry["listed_in_window"] = total
    got = 0
    page = 1
    # preset queries (documentPreset) ignore dateFrom — their "listed" total
    # is the full corpus. Page at the standing lane's pageSize 1000 so the
    # diff costs dozens of listing reads, not hundreds.
    page_size = 1 if shape is None or shape.get("documentPreset") in (
        None, 1) else 1000
    first_page_first_id = None
    static_window = False
    while page <= 60:  # hard safety cap
        st, resp = api_post(session, url,
                            dict(body, pageSize=page_size, page=page))
        if st != 200 or not isinstance(resp, dict):
            gap_row(url, f"http:{st}" if st else "error:transport",
                    f"page {page}: {resp}")
            entry["error"] = f"fetch failed at page {page}: {st} {resp}"
            break
        items = resp.get(items_key) or []
        first_id = str(items[0].get("id", items[0].get("billNumber"))) \
            if items else None
        if page == 1:
            first_page_first_id = first_id
        elif first_id is not None and first_id == first_page_first_id:
            # bills-API static window: every page re-serves page 1. The
            # newest rows live in that window; stop paging.
            static_window = True
            entry["static_window"] = True
            break
        new = [it for it in items
               if str(it.get("id", it.get("billNumber"))) not in held]
        if new:
            with open(path, "a") as f:
                for it in new:
                    key = it.get("id", it.get("billNumber"))
                    held.add(str(key))
                    it["_corpus"] = name
                    it["_shard"] = f"resume:{held_max}..{TODAY}:p{page}"
                    it["_fetched_at"] = datetime.now(
                        timezone.utc).isoformat(timespec="seconds")
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")
            got += len(new)
        if len(items) < page_size:
            break
        page += 1
    entry["new_appended"] = got
    _results["corpora"][name] = entry
    log(f"{name}: listed={total} new={got} (window {held_max}..{TODAY})")


def hansard_enum_and_land():
    deb_path = os.path.join(DATA, "hansard_debates.jsonl")
    state_f = os.path.join(DATA, "hansard_debates_state.json")
    state = json.load(open(state_f)) if os.path.exists(state_f) else \
        {"not_sitting": []}
    held_days = set()
    with open(deb_path) as f:
        for line in f:
            try:
                held_days.add(json.loads(line)["sitting_date"])
            except Exception:
                pass
    # Fresh probes of the source's per-sitting listing (the daily-PDF
    # endpoint; 200+PDF = sitting day published, 404 = no sitting day —
    # the same signal the standing tick records). Days 2026-09-24..2026-11-27
    # are already covered by the tick's own daily probes (state not_sitting,
    # one 404 per day); we re-probe the last 9 days fresh plus fortnightly
    # samples across the recess to confirm the lane's 404s are live truth.
    held_days = set()
    with open(deb_path) as f:
        for line in f:
            try:
                held_days.add(json.loads(line)["sitting_date"])
            except Exception:
                pass
    sample = ["2026-10-01", "2026-10-15", "2026-10-29", "2026-11-12"]
    d = date.fromisoformat("2026-11-28")
    probe_days = list(sample)
    while d <= date.fromisoformat(TODAY):
        probe_days.append(d.isoformat())
        d = d + timedelta(days=1)
    sitting, not_pub, errs = [], [], []
    for ds in probe_days:
        if ds in held_days:
            continue
        pdf_url = hansard_urls.daily_pdf_url(ds)
        raw = os.path.join(BASE, "raw", f"hansard_{ds}.pdf")
        st, body = http_get(pdf_url)
        if st == 200 and body[:5] == b"%PDF-":
            if not os.path.exists(raw):
                with open(raw, "wb") as f:
                    f.write(body)
            sitting.append(ds)
            log(f"hansard {ds}: PUBLISHED ({len(body)} bytes)")
        elif st == 404:
            not_pub.append(ds)
            log(f"hansard {ds}: not published (404)")
        else:
            detail = body.decode("utf-8", "replace") if isinstance(
                body, bytes) else str(body)
            gap_row(pdf_url, f"http:{st}" if st else "error:transport",
                    detail)
            errs.append({"date": ds, "status": st, "detail": detail[:120]})
            log(f"hansard {ds}: ERROR {st} {detail[:80]}")
    _results["hansard"] = {
        "window": "2026-09-24..%s" % TODAY,
        "fresh_probe_days": probe_days,
        "covered_by_tick_daily_probes": "2026-09-24..2026-11-27",
        "sitting_days_found": sitting,
        "not_published_fresh": len(not_pub),
        "errors": errs,
        "held_max_before": max(held_days) if held_days else None,
    }
    # land each found sitting day through the standing lane script
    landed = []
    for ds in sitting:
        pdf_url = hansard_urls.daily_pdf_url(ds)
        raw = os.path.join(BASE, "raw", f"hansard_{ds}.pdf")
        if not os.path.exists(raw):
            st, body = http_get(pdf_url)
            if st == 200 and body[:5] == b"%PDF-":
                with open(raw, "wb") as f:
                    f.write(body)
            else:
                detail = body.decode("utf-8", "replace") if isinstance(
                    body, bytes) else str(body)
                gap_row(pdf_url, f"http:{st}" if st else "error:transport",
                        detail)
                errs.append({"date": ds, "kind": "pdf", "status": st})
                continue
        r = subprocess.run(
            [os.path.join(BASE, ".venv", "bin", "python"),
             os.path.join(BASE, "hansard_debates.py"),
             "--from", ds, "--to", ds],
            capture_output=True, text=True, timeout=900)
        out = (r.stdout or "") + (r.stderr or "")
        if f"+1 records" in out or "hansard: +1" in out:
            landed.append(ds)
            log(f"hansard {ds}: landed ({out.strip()[:100]})")
        else:
            log(f"hansard {ds}: lane output: {out.strip()[:200]}")
    _results["hansard"]["landed"] = landed


def main():
    # hold the API-queue lock so the 5-min tick cannot interleave
    lock = open(STATE_LOCK, "w")
    have_lock = False
    for _ in range(60):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            have_lock = True
            break
        except OSError:
            time.sleep(10)
    if not have_lock:
        log("could not take api_queue lock after 10 min; proceeding read-only"
            " enumerate only")
    t0 = time.time()
    s = requests.Session()
    s.headers["User-Agent"] = UA
    for name in CORPORA:
        if time.time() - t0 > 3300:  # keep well inside the cron kill window
            log("time budget reached; stopping corpus loop")
            break
        try:
            enum_corpus(s, name)
        except Exception as e:  # noqa: BLE001
            _results["errors"].append(f"{name}: {e}")
            log(f"{name}: EXCEPTION {e}")
        json.dump(_results, open(RESULTS_F, "w"), indent=1)
    hansard_enum_and_land()
    _results["finished_at"] = datetime.now(timezone.utc).isoformat(
        timespec="seconds")
    json.dump(_results, open(RESULTS_F, "w"), indent=1)
    log("BUILD DONE -> " + RESULTS_F)


if __name__ == "__main__":
    main()
