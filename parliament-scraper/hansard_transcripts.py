#!/usr/bin/env python3
"""Hansard transcript pages corpus — one record per sitting day (2024-01-01+).

Source: hansard.parliament.nz. The site serves each sitting day's debates as
a web page (SPA route /hansard-transcript/{date}); the content behind it and
the day PDF are served from static/api routes that bypass the Radware WAF:
  /api/data/daily/{date}                 day index JSON (404 = non-sitting)
  /api/resources/transcript/{date}       transcript document (JSON-wrapped HTML)
  /api/resources/daily/related/{d}/...   day PDF (hansard_debates.py scheme)

robots.txt: "User-agent: * / Allow: /".

Record per sitting day, appended to data/hansard_transcripts.jsonl
(append-only, ONE row per sitting day):
  url          transcript page address https://hansard.parliament.nz/hansard-transcript/{date}
  sitting_date YYYY-MM-DD
  lastmod      last-modified the source publishes — the ModDate carried by
               the sitting day's own published document (xmp:ModifyDate or
               /ModDate of the day PDF, kept as published incl. NZ offset).
               Absent when the source serves no day PDF for the day.
  fetched_at   when we read it (UTC)

The line format keeps exactly these keys, in this order. Nothing derived.

Failed reads append a row to /opt/data/querynz-estate/gaps/hansard_transcripts.jsonl
and move on. The walk is resumable (state file + record file), oldest-first,
2 s polite pacing between requests, soft time budget per run.

Usage:
  python3 hansard_transcripts.py                  # walk to today, 20 min budget
  python3 hansard_transcripts.py --time-budget 1200
  python3 hansard_transcripts.py --from 2026-10-01
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_F = os.path.join(BASE, "data", "hansard_transcripts.jsonl")
STATE_F = os.path.join(BASE, "data", "hansard_transcripts_state.json")
GAPS_F = "/opt/data/querynz-estate/gaps/hansard_transcripts.jsonl"
DEBATES_F = os.path.join(BASE, "data", "hansard_debates.jsonl")
SOURCE = "hansard.parliament.nz/hansard-transcript"
UA = "nz-parliament-research-scraper/1.0 (personal research; low rate)"
DEFAULT_FROM = "2024-01-01"
# Sitting days from this date onward are already enumerated in the
# hansard_debates.jsonl day-PDF walk — days before it need a calendar scan.
SCAN_CUTOFF = "2024-01-20"          # unused placeholder, replaced dynamically
PACING_S = 2.0
RETRIES = 2
SRC = "https://hansard.parliament.nz/api/data/daily/{d}"
SRC_TRANSCRIPT = "https://hansard.parliament.nz/api/resources/transcript/{d}"
SRC_PDF = ("https://hansard.parliament.nz/api/resources/daily/related/"
           "{d}/{d}-daily.pdf")
PAGE = "https://hansard.parliament.nz/hansard-transcript/{d}"

MODDATE_RE = re.compile(
    rb"/ModDate\(D:([0-9]{8,14}(?:Z|[+\-][0-9]{2}'[0-9]{2}'))")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default):
    try:
        with open(path) as f:
            c = f.read().strip()
            return json.loads(c) if c else default
    except Exception:
        return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def recorded_dates():
    out = set()
    if os.path.exists(OUT_F):
        with open(OUT_F) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.add(json.loads(line).get("sitting_date"))
                except ValueError:
                    pass
    out.discard(None)
    return out


def known_debates():
    """Sitting days the day-PDF walk has already covered."""
    days = set()
    if os.path.exists(DEBATES_F):
        with open(DEBATES_F) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                    if r.get("sitting_date"):
                        days.add(r["sitting_date"])
                except ValueError:
                    pass
    return days


def fetch(url, timeout=60, max_bytes=None):
    """(status, buffer). status 0 = transport error, buffer = message."""
    last = Exception("no attempt")
    for attempt in range(RETRIES + 1):
        time.sleep(PACING_S)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read(max_bytes) if max_bytes else r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, b""
            last = e
            if e.code >= 500 and attempt < RETRIES:
                time.sleep(10)
                continue
        except Exception as e:  # noqa: BLE001 — transient network, retry
            last = e
            if attempt < RETRIES:
                time.sleep(10)
    return 0, str(last).encode()


def gap_row(url, status, detail, when):
    os.makedirs(os.path.dirname(GAPS_F), exist_ok=True)
    row = {"source": SOURCE, "url": url, "reason": "error",
           "status": status, "detail": detail, "at": when}
    with open(GAPS_F, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def parse_moddate(body):
    """Last-modified as published in the day document. ISO 8601, else None."""
    m = re.search(rb"xmp:ModifyDate>([^<]{16,40})<", body)
    if m:
        v = m.group(1).decode("ascii", "replace").strip()
        # already ISO-ish, e.g. 2026-10-08T03:11:00Z
        if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", v):
            return v
    m = MODDATE_RE.search(body) or re.search(
        rb"/ModDate\((D:[0-9]{8,14}[^)]*)\)", body)
    if not m:
        return None
    s = m.group(1)
    if isinstance(s, bytes):
        s = s.decode("ascii", "replace")
    s = s.lstrip("D:")
    digits = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})?", s)
    if not digits:
        return None
    y, mo, dd, hh, mm, ss = digits.groups(default="00")
    tail = s[digits.end():]
    if tail.startswith("Z"):
        return f"{y}-{mo}-{dd}T{hh}:{mm}:{ss}Z"
    tzo = re.match(r"([+\-])(\d{2})'(\d{2})'", tail)
    if tzo:
        return (f"{y}-{mo}-{dd}T{hh}:{mm}:{ss}"
                f"{tzo.group(1)}{tzo.group(2)}:{tzo.group(3)}")
    return f"{y}-{mo}-{dd}T{hh}:{mm}:{ss}Z"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="from_", default=DEFAULT_FROM)
    ap.add_argument("--to",
                    default=(date.today() + timedelta(days=1)).isoformat())
    ap.add_argument("--time-budget", type=float, default=1200)
    args = ap.parse_args()
    t0 = time.time()

    state = load_json(STATE_F, {"non_sitting": [], "cursor": None,
                                "days": {}})
    done = recorded_dates()
    known = known_debates()
    scan_start = date.fromisoformat(args.from_)
    d = date.fromisoformat(state.get("cursor") or args.from_)
    end = date.fromisoformat(args.to)
    # first date covered by the day-PDF enumeration, if any
    first_known = min(known) if known else None
    non_sitting = set(state["non_sitting"])
    state_days = state.setdefault("days", {})   # per-day run ledger

    rows = []
    gaps = []
    probed = 0
    while d <= end:
        if args.time_budget and time.time() - t0 > args.time_budget:
            break
        ds = d.isoformat()
        d += timedelta(days=1)
        state["cursor"] = ds
        if ds in done or ds in non_sitting:
            continue
        # enumeration: 2024-01-01..first PDF-known day comes from the calendar
        # scan; later days are already enumerated by the day-PDF walk.
        if first_known and ds < first_known:
            info = state_days.get(ds)
            if info is None:
                st, body = fetch(SRC.format(d=ds), max_bytes=65536)
                probed += 1
                if st == 404:
                    non_sitting.add(ds)
                    state["non_sitting"] = sorted(non_sitting)
                    save_json(STATE_F, state)
                    continue
                if st != 200:
                    status = f"http:{st}" if st else "error:transport"
                    gap_row(SRC.format(d=ds), status,
                            body[:120].decode("utf-8", "replace"), now_iso())
                    gaps.append(ds)
                    continue
                info = {"sitting": True}
                state_days[ds] = info
            if not info.get("sitting"):
                continue
        elif first_known and ds >= first_known and ds not in known:
            continue  # enumerated by the day-PDF walk; 404s were resolved there
        # ---- sitting day: transcript page presence + published last-modified
        info = state_days.setdefault(ds, {"sitting": True})
        st, body = fetch(SRC_TRANSCRIPT.format(d=ds), max_bytes=262144)
        if st != 200:
            status = f"http:{st}" if st else "error:transport"
            detail = body[:120].decode("utf-8", "replace")
            if st == 404:
                detail = "sitting day in day index but no transcript page"
            gap_row(SRC_TRANSCRIPT.format(d=ds), status, detail, now_iso())
            gaps.append(ds)
            save_json(STATE_F, state)
            continue
        st, body = fetch(SRC_PDF.format(d=ds))
        if st == 404:
            lastmod = None          # source publishes no day doc for it
            info["no_pdf"] = True
        elif st != 200:
            status = f"http:{st}" if st else "error:transport"
            gap_row(SRC_PDF.format(d=ds), status,
                    body[:120].decode("utf-8", "replace"), now_iso())
            gaps.append(ds)
            save_json(STATE_F, state)
            continue
        else:
            lastmod = parse_moddate(body)
        row = {"url": PAGE.format(d=ds), "sitting_date": ds}
        if lastmod:
            row["lastmod"] = lastmod
        row["fetched_at"] = now_iso()
        with open(OUT_F, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        rows.append(ds)
        state_days[ds] = info
        save_json(STATE_F, state)
        done.add(ds)

    save_json(STATE_F, state)
    line = (f"hansard_transcripts: scanned_days={probed} "
            f"recorded={len(rows)} gaps={len(gaps)} "
            f"cursor={state['cursor']}")
    if rows:
        line += f" ({rows[0]} .. {rows[-1]})"
    print(line)


if __name__ == "__main__":
    sys.exit(main())
