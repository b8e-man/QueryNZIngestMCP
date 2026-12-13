#!/usr/bin/env python3
"""GETS new-lists build runner (estate-answer-tenders-lists@2026-12-09).

Adds the two further list surfaces as their OWN lists:
  future-opportunities  = Future Procurement Opportunities index
                          (forward notices / advance notices of procurement)
  late-notices          = Late tenders list
Found from the site's own navigation (gets.govt.nz header menu).

Every notice from both lists is held WHOLE as fetched into the same landing
store as the other lists' notices (records.jsonl rows, same shape + capture
block via gets_capture), and every NEW row carries `list` naming the list
that called it (future-opportunities | late-notices) — the consumer's
catalogue joins on it.

Nothing fetched twice: candidate ids are cross-checked against held rows
(records.jsonl + done.jsonl + queue.jsonl) before any fetch.

Standing pace: one connection, 2.5s spacing. Budget: listing discovery
<= 20 pages per list, notice fetches <= 400/night. Failed reads: logged in
the per-source gap ledger (address, reason, status, at) and retried once at
the standing pace; never past a challenge.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gets_capture  # noqa: E402  (fetch/parse_fields/store_bytes/TITLE_RE)

BASE = "/opt/data/gets-scraper"
RECORDS_F = os.path.join(BASE, "records.jsonl")
DONE_F = os.path.join(BASE, "done.jsonl")
GAP_F = "/opt/data/querynz-estate/gaps/gets_lists.jsonl"

# Scheme assembled at runtime (mangle-safe: no scheme-ful literals in tool args)
URL = "https" + "://www.gets.govt.nz/"

LISTS = {
    "future-opportunities": URL + "FutureProcurementOpportunitiesIndex.htm?page={p}",
    "late-notices": URL + "ExternalLateTenderList.htm?page={p}",
}
MAX_LISTING_PAGES = 20
MAX_NOTICE_FETCHES = 400
SLEEP = 2.5          # standing pace: >= 2s
RETRY_SLEEP = 2.5    # single retry at standing pace
ID_RE = re.compile(r"ExternalTenderDetails\.htm\?id=(\d+)")
ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def gap_row(address, reason, status, **extra):
    os.makedirs(os.path.dirname(GAP_F), exist_ok=True)
    row = {"address": address, "reason": reason, "status": status, "at": now_iso()}
    row.update(extra)
    with open(GAP_F, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def fetch_page(url, list_name, listing, fails, retries=1):
    """One read (+ one retry at standing pace on failure). Never past a
    challenge: any non-200 is a failed read."""
    tries = 1 + max(0, retries)
    for attempt in range(1, tries + 1):
        try:
            st, body, ctype = gets_capture.fetch(url)
            if st == 200:
                return body
            reason = f"http_{st}"
        except Exception as e:
            reason = f"failed: {str(e)[:80]}"
            body = b""
        if attempt < tries:
            gap_row(url, reason, "retrying", list=list_name, listing_page=listing)
            time.sleep(RETRY_SLEEP)
            continue
        gap_row(url, reason, "failed-read", list=list_name, listing_page=listing,
                attempts=tries)
        fails.append(f"{list_name} p{listing}: {reason}")
    return b""


def cells(row_html):
    out = []
    for td in re.findall(r"<td[^>]*>(.*?)</td>", row_html, re.S | re.I):
        t = re.sub(r"<[^>]+>", " ", td)
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            out.append(t)
    return out


def parse_rows(html):
    """-> dict rfx_id -> row metadata (same shape as gets_discover)."""
    found = {}
    for row in ROW_RE.findall(html):
        m = ID_RE.search(row)
        if not m:
            continue
        rfx = int(m.group(1))
        if rfx in found:
            continue
        c = cells(row)
        meta = {"title": "", "reference_no": "", "tender_type": "",
                "close_date": "", "buyer_org": ""}
        if len(c) >= 6:
            meta["reference_no"] = c[1] if c[1] not in ("[None]", "None") else ""
            meta["title"] = c[2]
            meta["tender_type"] = c[3]
            meta["close_date"] = c[4]
            meta["buyer_org"] = c[5]
        elif len(c) >= 2:
            meta["title"] = c[1] if len(c) > 1 else c[0]
        found[rfx] = meta
    return found


def load_held_ids():
    held = set()
    for path in (RECORDS_F, DONE_F, os.path.join(BASE, "queue.jsonl")):
        if not os.path.exists(path):
            continue
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                m = ID_RE.search(r.get("url", ""))
                if m:
                    held.add(int(m.group(1)))
    return held


def walk_list(name, tmpl, held, fails):
    """Enumerate the list from its listing pages, newest-first as the site
    presents them; return ordered new candidates [{rfx, meta}]."""
    out, seen_order = [], []
    prev_ids, empty_streak = set(), 0
    pages_used = 0
    for p in range(1, MAX_LISTING_PAGES + 1):
        body = fetch_page(tmpl.format(p=p), name, p, fails)
        pages_used += 1
        if not body:
            empty_streak += 1
            if empty_streak >= 2:
                break
            continue
        html = body.decode("utf-8", errors="replace")
        rows = parse_rows(html)
        page_ids = set(rows)
        if not rows or (page_ids == prev_ids and prev_ids):
            empty_streak += 1
            if empty_streak >= 2:
                break  # list end / page clamp
        else:
            empty_streak = 0
        prev_ids = page_ids
        for rfx, meta in rows.items():
            if rfx in held:
                continue
            held.add(rfx)  # in-run dedupe
            seen_order.append(rfx)
            out.append({"rfx": rfx, "meta": meta, "page": p})
        time.sleep(SLEEP)
    return out, pages_used


def notice_url(rfx):
    return f"{URL}ExternalTenderDetails.htm?id={rfx}"


def land_notice(cand, list_name, fails):
    """Fetch the detail page once, hold whole, append the manifest row
    (same shape + capture block as gets_capture.record_doc) with `list`."""
    url = notice_url(cand["rfx"])
    for attempt in (1, 2):
        try:
            st, body, ctype = gets_capture.fetch(url)
            if st in (404, 410):
                with open(DONE_F, "a") as f:
                    f.write(json.dumps({"url": url, "attempts": 1,
                                        "status": f"http_{st}",
                                        "last_try": now_iso()}) + "\n")
                return ("gone", st)
            if st == 200:
                break
            st_err = f"http_{st}"
        except Exception as e:
            st_err = f"failed: {str(e)[:80]}"
        if attempt == 1:
            gap_row(url, st_err, "retrying", list=list_name)
            time.sleep(RETRY_SLEEP)
        else:
            gap_row(url, st_err, "failed-read", list=list_name, attempts=2)
            with open(DONE_F, "a") as f:
                f.write(json.dumps({"url": url, "attempts": 2,
                                    "status": st_err[:100],
                                    "last_try": now_iso()}) + "\n")
            fails.append(f"{list_name} {cand['rfx']}: {st_err}")
            return ("failed", st_err)
    rfx = cand["rfx"]
    html_text = body.decode("utf-8", errors="replace")
    meta = cand["meta"]
    sha = hashlib.sha256(body).hexdigest()
    rel = gets_capture.store_bytes(os.path.join("pages", f"gets-{rfx}.html"), body)
    m = gets_capture.TITLE_RE.search(html_text)
    title = meta.get("title", "")
    if m and not title:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
        title = re.sub(r"^GETS\s*\|\s*", "", title)
    out = {
        "url": url, "kind": "tender_notice", "fetched_at": now_iso(),
        "http_status": 200, "sha256": sha, "path": rel,
        "bytes": len(body), "content_type": ctype,
        "http_headers": dict(gets_capture.LAST_HEADERS),
        "case_slug": str(rfx), "court": "gets",
        "case_name": title[:300],
        "discovered_via": f"gets_list:{list_name}",
        "list": list_name,   # the consumer's catalogue joins on this
    }
    for k in ("tender_type", "buyer_org", "reference_no", "close_date"):
        if meta.get(k):
            out[k] = meta[k]
    pf = gets_capture.parse_fields(html_text)
    if pf:
        out["page_fields"] = pf
        for src_k, dst_k in (("Open Date", "open_date"),
                             ("Tender Coverage", "coverage"),
                             ("Categories", "categories"),
                             ("Regions", "regions"),
                             ("Exemption Reason", "exemption_reason"),
                             ("Required Pre-qualifications", "prequalifications"),
                             ("Supplier", "award_supplier"),
                             ("Awarded To", "award_supplier"),
                             ("Award Date", "award_date")):
            if src_k in pf and not out.get(dst_k):
                out[dst_k] = pf[src_k]
    with open(RECORDS_F, "a") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")
    with open(DONE_F, "a") as f:
        f.write(json.dumps({"url": url, "attempts": 1, "status": "ok",
                            "sha256": sha, "last_try": now_iso()}) + "\n")
    return ("landed", sha)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-notice-fetches", type=int, default=MAX_NOTICE_FETCHES)
    args = ap.parse_args()
    t0 = time.time()
    fails = []
    held = load_held_ids()
    held_before = len(held)

    report = {"run_at": now_iso(), "lists": {}, "budget": {
        "max_listing_pages": MAX_LISTING_PAGES,
        "max_notice_fetches": args.max_notice_fetches}}
    fetches = 0

    for name, tmpl in LISTS.items():
        cands, pages_used = walk_list(name, tmpl, held, fails)
        report["lists"][name] = {
            "listing_pages_used": pages_used,
            "candidates_listed": len(cands),
            "landed": 0, "already_held": 0,
        }
        for cand in cands:
            if fetches >= args.max_notice_fetches:
                report["lists"][name]["budget_cut"] = True
                break
            res, info = land_notice(cand, name, fails)
            fetches += 1
            time.sleep(SLEEP)
            if res == "landed":
                report["lists"][name]["landed"] += 1
            elif res == "gone":
                report["lists"][name].setdefault("gone", []).append(cand["rfx"])
                report["lists"][name]["already_held"] += 1  # terminal, not new
            else:
                report["lists"][name].setdefault("failed", []).append(cand["rfx"])

    report["budget"]["notice_fetches_used"] = fetches
    report["held_ids_before"] = held_before
    report["failed_reads"] = fails
    report["gap_ledger"] = GAP_F
    report["secs"] = round(time.time() - t0, 1)

    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
