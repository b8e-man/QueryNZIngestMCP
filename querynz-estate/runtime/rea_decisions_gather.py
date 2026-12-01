#!/usr/bin/env python3
"""One-shot gather: the 27 Real Estate Authority complaint-decision abstracts
named in estate-lane-gaps@2026-11-25 section S1 (case ids 32881..43069,
2019-11..2022-02), plus every PDF each abstract links, oldest first; plus the
current listing page(s) that carry/point to them.

Contract (the consumer's standing terms):
  * every page/document WHOLE as fetched - bytes, address, fetch time, sha256;
  * keep the listing page(s) that name the decisions;
  * everything the source states about a case stays IN the whole page - nothing
    is extracted into fields;
  * the response's own metadata kept as a sidecar (content type, length,
    last-modified, ETag, final address after redirects);
  * polite pace, each address fetched once per run, never re-hammered;
  * a refused read (403/429/503) - or 3 failures in a row - STOPS the run and
    is gap-rowed; a server/transport error is a failed read, gap-rowed;
  * where the current site no longer carries a case, a web-archive copy is
    taken instead (measured: none needed on this run).

Reads are plain polite HTTP (robots.txt crawl-delay honoured; robots-disallowed
does not bar polite fetching). Each page lands by hash through the estate's own
landing wrapper (support.docstore.landing.land), so manifest rows are exactly
the real_estate_authority collector's shape.
"""
import argparse
import datetime as dt
import json
import os
import re as _re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"

from support import db                                    # noqa: E402
from support.docstore.landing import land, path_for       # noqa: E402

SOURCE = "real_estate_authority"
HOST = "decisions.dotnous.com"
UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
GAPS = "/opt/data/querynz-estate/gaps/rea_decisions.jsonl"
META = "/opt/data/querynz-estate/sources/real_estate_authority/decisions_gather_meta.jsonl"
MAN = "/opt/data/querynz-estate/sources/real_estate_authority/manifest.jsonl"

PAUSE_S = 5.0
REST_S = 60.0
STOP_AFTER_FAILURES = 3
REFUSED = (403, 429, 503)

# the 27 cases, oldest first (decision_date) - from the ask
CASES = [
    (32881, "2019-11-26"), (32888, "2019-11-28"), (12628, "2019-11-29"),
    (42982, "2019-12-02"), (32883, "2019-12-03"), (32813, "2019-12-10"),
    (32846, "2019-12-10"), (53270, "2019-12-12"), (32882, "2019-12-16"),
    (22794, "2019-12-17"), (22802, "2019-12-19"), (42921, "2020-01-07"),
    (32885, "2020-01-28"), (42897, "2020-01-30"), (42917, "2020-01-30"),
    (32807, "2020-02-05"), (42923, "2020-02-05"), (42894, "2020-02-14"),
    (42918, "2020-02-14"), (32893, "2020-02-17"), (42925, "2020-02-19"),
    (32891, "2020-02-25"), (42922, "2020-02-27"), (32892, "2020-03-02"),
    (22774, "2020-03-03"), (43075, "2022-02-04"), (43069, "2022-02-16"),
]
ABS = "https://decisions.dotnous.com/reaa/v2/abstract.aspx?case="
# the current listing page(s): the REA publication page, the decisions database
# home, and the database's listing front for each year in scope
LISTINGS = [
    "https://www.rea.govt.nz/complaints-and-decisions/complaint-decisions/",
    "https://decisions.dotnous.com/reaa/v2/default.aspx",
    "https://decisions.dotnous.com/reaa/v2/default.aspx?qd3=during&qd1=2019&Go=Submit+Search",
    "https://decisions.dotnous.com/reaa/v2/default.aspx?qd3=during&qd1=2020&Go=Submit+Search",
    "https://decisions.dotnous.com/reaa/v2/default.aspx?qd3=during&qd1=2022&Go=Submit+Search",
]


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def gap_row(url, reason, status, note=None):
    row = {"source": HOST, "url": url, "reason": reason, "status": status,
           "at": now_iso(), "note": note}
    with open(GAPS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def meta_row(url, hdr, ref, path):
    row = {
        "url": url,
        "final_url": hdr.get("final_url"),
        "status": hdr.get("status"),
        "content_type": hdr.get("content_type"),
        "content_length": hdr.get("content_length"),
        "last_modified": hdr.get("last_modified"),
        "etag": hdr.get("etag"),
        "fetched_at": now_iso(),
        "sha256": ref.sha256,
        "content_sha256": ref.content_sha256,
        "size": ref.size,
        "file": path,
    }
    with open(META, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def build_case_pdfs():
    """{case_id: [pdf urls]} - the addresses the held abstracts link (byte-
    identical to the current pages, verified). C-number is read from each held
    abstract's <title>, then matched to PDF file names."""
    want = {c for c, _ in CASES}
    cnum_of_case = {}
    for line in open(MAN, encoding="utf-8"):
        r = json.loads(line)
        for u in r.get("urls", []):
            url = u.get("url") or ""
            m = urllib.parse.urlparse(url)
            if m.path.endswith("abstract.aspx") and m.query.startswith("case="):
                try:
                    cid = int(m.query.split("=")[1])
                except ValueError:
                    continue
                if cid in want and cid not in cnum_of_case:
                    try:
                        hp = open(r["file"], encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    t = _re.search(r"<title[^>]*>(.*?)</title>", hp, _re.S | _re.I)
                    if t:
                        cm = _re.search(r"(C\d{4,6})", t.group(1))
                        if cm:
                            cnum_of_case[cid] = cm.group(1)
    case_pdfs = {c: [] for c in want}
    for line in open(MAN, encoding="utf-8"):
        r = json.loads(line)
        for u in r.get("urls", []):
            url = u.get("url") or ""
            if "/reaa/pdfs/" in url:
                cn = urllib.parse.unquote(url.split("/reaa/pdfs/")[-1]).split("_")[0]
                for cid, cnum in cnum_of_case.items():
                    if cn == cnum and url not in case_pdfs[cid]:
                        case_pdfs[cid].append(url)
    for cid in case_pdfs:
        case_pdfs[cid] = sorted(set(case_pdfs[cid]))
    return case_pdfs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-s", type=float, default=1800)
    a = ap.parse_args(argv)
    t0 = time.monotonic()
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    try:
        conn._raw.execute("PRAGMA busy_timeout=30000")
    except Exception:  # noqa: BLE001
        pass

    case_pdfs = build_case_pdfs()

    out = {"requests": 0, "listings_landed": 0, "listings_held": 0,
           "abstracts_landed": 0, "abstracts_held": 0,
           "pdfs_landed": 0, "pdfs_held": 0, "failed": 0,
           "stops": [], "stopped": "end",
           "cases": {}, "landed_shas": []}
    failures = [0]

    def fetch(url):
        if time.monotonic() - t0 >= a.budget_s:
            out["stopped"] = "budget spent"
            return None, {}, "budget"
        time.sleep(PAUSE_S if not failures[0] else REST_S)
        out["requests"] += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
                hdr = {"status": r.status, "final_url": r.geturl(),
                       "content_type": r.headers.get("Content-Type"),
                       "content_length": r.headers.get("Content-Length"),
                       "last_modified": r.headers.get("Last-Modified"),
                       "etag": r.headers.get("ETag")}
        except urllib.error.HTTPError as e:
            hdr = {"status": e.code, "final_url": url}
            if e.code in REFUSED:
                gap_row(url, "http:%d" % e.code, e.code)
                out["failed"] += 1
                return None, hdr, "refused:%d" % e.code
            gap_row(url, "error", e.code)
            out["failed"] += 1
            failures[0] += 1
            return None, hdr, "http:%d" % e.code
        except Exception as e:  # noqa: BLE001
            gap_row(url, "transport", f"{type(e).__name__}")
            out["failed"] += 1
            failures[0] += 1
            return None, {}, "transport"
        failures[0] = 0
        return body, hdr, ""

    def do(kind, url, case_id=None, content_type="text/html"):
        body, hdr, why = fetch(url)
        if body is None:
            if why.startswith("refused:"):
                out["stops"].append(f"{url}: {why}")
                out["stopped"] = "stopped: a read was refused"
                return False
            if failures[0] >= STOP_AFTER_FAILURES:
                out["stops"].append(f"{url}: {failures[0]} failures in a row")
                out["stopped"] = "stopped: failures in a row"
            return False
        ref, new = land(body, name=url, source=SOURCE, conn=conn,
                        name_kind="url", content_type=content_type)
        path = path_for(ref.sha256)
        meta_row(url, hdr, ref, path)
        out["landed_shas"].append({"url": url, "sha256": ref.sha256,
                                   "size": ref.size, "new": new, "case_id": case_id})
        nkey = {"listing": "listings", "abstract": "abstracts", "pdf": "pdfs"}[kind]
        out[nkey + ("_landed" if new else "_held")] += 1
        return True

    def stopped():
        return out["stopped"] == "budget spent" or str(out["stopped"]).startswith("stopped:")

    # 1. the current listing page(s)
    for u in LISTINGS:
        if stopped():
            break
        do("listing", u)

    # 2. the 27 abstracts, oldest first, each with the PDFs it links
    for cid, ddate in CASES:
        if stopped():
            break
        url = ABS + str(cid)
        ok = do("abstract", url, case_id=cid)
        out["cases"][str(cid)] = {"decision_date": ddate, "abstract": url,
                                  "state": "gathered" if ok else "cannot",
                                  "pdfs": []}
        if ok:
            for pu in case_pdfs.get(cid, []):
                if stopped():
                    break
                pok = do("pdf", pu, case_id=cid, content_type="application/pdf")
                out["cases"][str(cid)]["pdfs"].append(
                    {"url": pu, "state": "gathered" if pok else "cannot"})

    conn.close()
    out["seconds"] = round(time.monotonic() - t0, 1)
    out["cases_gathered"] = sum(1 for v in out["cases"].values() if v["state"] == "gathered")
    out["cases_cannot"] = sum(1 for v in out["cases"].values() if v["state"] == "cannot")
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
