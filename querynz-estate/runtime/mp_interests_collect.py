#!/usr/bin/env python3
"""mp-interests collector — Register of Pecuniary and Other Specified Interests
of Members of Parliament (J.7 tabled papers), one-shot build 2026-12-04.

Enumerates the J.7-family papers (J.7 / J.7A / J.7B plus the 2006 errata, all
shouldered inside the J.7 series) from the parliament-scraper tabled-papers
index, fetches each paper's PDF whole as fetched (bytes + sha256 + the
response's own metadata), and lands it into the estate store through
support.docstore.landing.land. Polite pacing 5 s between reads; each address
fetched once per run; a challenge is classified once, gap-rowed, and stops the
run; 3 transport/http failures in a row stop the run.

Manifest rows land in sources/mp_interests/manifest.jsonl (row shape is the
estate collector's, written by land()). The response's own metadata is kept
per fetch in sources/mp_interests/mp_interests_meta.jsonl (sidecar). Every
failed read appends one row to gaps/mp_interests.jsonl.

Prior byte-copies held by the parliament-scraper (doc_pdfs manifest, sha256
per document) are used only as a cross-check, never a substitute for the
fetch. Run with runtime/.venv/bin/python.
"""
import datetime as dt
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or "1"

from support import db                                    # noqa: E402
from support.docstore.landing import land, path_for       # noqa: E402
import mp_interests_enum as enum                          # noqa: E402

SOURCE = "mp_interests"
UA = "QueryNZ/1.0 (research aggregator; contact: admin@followthemoney.nz)"
GAPS = "/opt/data/querynz-estate/gaps/mp_interests.jsonl"
META = os.path.join(os.environ["QV4_SOURCES"], SOURCE, "mp_interests_meta.jsonl")
DETAIL = os.path.join(os.environ["QV4_SOURCES"], SOURCE, "mp_interests_run_detail.json")

PAUSE_S = 5.0
REST_S = 60.0
STOP_AFTER_FAILURES = 3
REFUSED = (403, 429, 503)
CHALLENGE_MARKS = ("cf-chl", "challenge-platform", "just a moment", "attention required",
                   "captcha", "radware", "incapsula", "_incapsula_", "are you a human",
                   "access denied", "pardon our interruption")
CHALLENGE_PAGE_MAX = 64 * 1024


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def gap_row(url, reason, note=None):
    row = {"source": SOURCE, "url": url, "reason": reason, "status": "open",
           "at": now_iso()}
    if note:
        row["note"] = note
    os.makedirs(os.path.dirname(GAPS), exist_ok=True)
    with open(GAPS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def meta_row(url, doc, hdr, ref, path, scrape_sha, scrape_match):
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
        "paper_id": doc["paper_id"],
        "shoulder": doc["shoulder"],
        "parliament": doc["parliament"],
        "publication_date": doc["publication_date"],
        "scraped_copy_sha256": scrape_sha,
        "scraped_copy_match": scrape_match,
    }
    with open(META, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def looks_like_challenge(body):
    """A challenge shell: block markers near the front, and content that is a
    shell, not a PDF."""
    if body[:4] == b"%PDF":
        return False
    n = len(body)
    head = body[:4096].lower()
    if any(m.encode() in head for m in CHALLENGE_MARKS):
        return True
    if n <= CHALLENGE_PAGE_MAX and any(b"html" in body[:2048].lower() for _ in [0]):
        return True
    return False


def main():
    docs = enum.enumerate_docs()
    docs = sorted(docs, key=lambda d: (d["year"], d["shoulder"], d["paper_id"]))
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    try:
        conn._raw.execute("PRAGMA busy_timeout=30000")
    except Exception:  # noqa: BLE001
        pass

    out = {"run_at": now_iso(), "requests": 0, "landed": 0, "held": 0,
           "failed": 0, "stopped": None, "docs": [], "failed_reads": []}
    failures = [0]
    stopped = [False]

    def fetch(url):
        time.sleep(PAUSE_S if not failures[0] else REST_S)
        out["requests"] += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                body = r.read()
                hdr = {"status": r.status, "final_url": r.geturl(),
                       "content_type": r.headers.get("Content-Type"),
                       "content_length": r.headers.get("Content-Length"),
                       "last_modified": r.headers.get("Last-Modified"),
                       "etag": r.headers.get("ETag")}
        except urllib.error.HTTPError as e:
            body = None
            hdr = {"status": e.code, "final_url": url}
        except Exception as e:  # noqa: BLE001
            return None, {"status": None, "final_url": url}, "transport"
        return body, hdr, ""

    for doc in docs:
        if stopped[0]:
            break
        url = doc["download_url"]
        if not url:
            gap_row(url or "(no url)", "no_download_url_in_scrape_index",
                    note="paper_id %s" % doc["paper_id"])
            out["failed"] += 1
            out["failed_reads"].append({"url": url, "reason": "no_download_url_in_scrape_index"})
            continue

        body, hdr, why = fetch(url)
        if body is None:
            why = why or ("http:%s" % hdr.get("status"))
            reason = "http:%s" % hdr["status"] if hdr.get("status") else "transport"
            if hdr.get("status") in REFUSED:
                gap_row(url, "http:%d refused" % hdr["status"])
                out["stops"] = out.get("stops", []) + [f"{url}: refused"]
                out["stopped"] = "stopped: a read was refused"
                stopped[0] = True
            else:
                gap_row(url, reason)
                failures[0] += 1
                if failures[0] >= STOP_AFTER_FAILURES:
                    out["stopped"] = "stopped: %d failures in a row" % failures[0]
                    stopped[0] = True
            out["failed"] += 1
            out["failed_reads"].append({"url": url, "reason": reason,
                                        "status": hdr.get("status")})
            continue

        if not body or looks_like_challenge(body):
            gap_row(url, "challenge")
            out["failed"] += 1
            out["failed_reads"].append({"url": url, "reason": "challenge",
                                        "status": hdr.get("status")})
            out["stopped"] = "stopped: challenge classified"
            stopped[0] = True
            continue

        failures[0] = 0
        try:
            ref, new = land(body, name=url, source=SOURCE, conn=conn,
                            name_kind="url", content_type="application/pdf")
        except Exception as e:  # noqa: BLE001
            gap_row(url, "error", note="land failed: %s" % type(e).__name__)
            out["failed"] += 1
            out["failed_reads"].append({"url": url, "reason": "land:%s" % type(e).__name__})
            failures[0] += 1
            continue

        path = path_for(ref.sha256)
        sha = hashlib.sha256(body).hexdigest()
        scrape_match = None
        if doc.get("local_sha256"):
            scrape_match = (sha == doc["local_sha256"])
            if not scrape_match and doc.get("local_copy_path") and os.path.exists(doc["local_copy_path"]):
                local = hashlib.sha256(open(doc["local_copy_path"], "rb").read()).hexdigest()
                scrape_match = (sha == local)
        meta_row(url, doc, hdr, ref, path, doc.get("local_sha256"), scrape_match)
        out["landed"] += 1 if new else 0
        out["held"] += 0 if new else 1
        entry = {"url": url, "sha256": ref.sha256, "size": ref.size, "new": new,
                 "status": hdr.get("status"), "matches_scraped_copy": scrape_match,
                 "scrape_copy_sha": doc.get("local_sha256"),
                 "file": path, "readback_ok": None}
        try:
            got = open(path, "rb").read()
            entry["readback_ok"] = (hashlib.sha256(got).hexdigest() == ref.sha256
                                    and len(got) == ref.size)
        except OSError:
            pass
        out["docs"].append(entry)

    conn.close()
    out["total_docs"] = len(docs)
    out["seconds"] = "cancelled"
    os.makedirs(os.path.dirname(DETAIL), exist_ok=True)
    with open(DETAIL, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    summary = {"run_at": out["run_at"], "total_docs": out["total_docs"],
               "requests": out["requests"], "landed": out["landed"],
               "held": out["held"], "failed": out["failed"],
               "stopped": out["stopped"],
               "failed_reads": out["failed_reads"]}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
