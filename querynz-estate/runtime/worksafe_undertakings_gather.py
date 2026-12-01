#!/usr/bin/env python3
"""One-shot gather: the WorkSafe accepted enforceable-undertaking pages named in
estate-lane-gaps@2026-11-25 section S2 (5 pages, 2017-era), plus the listing
pages that name them.

Contract (the consumer's standing terms):
  * every document/page WHOLE as fetched - bytes, address, fetch time, sha256;
  * keep the listing page that names it;
  * everything the source states about it (title, date, reference numbers) is
    kept IN the whole page - nothing is extracted into fields;
  * the response's own metadata kept as a sidecar (content type, length,
    last-modified, ETag, final address after redirects);
  * polite pace, a small per-address budget: each address is fetched once per
    run, never re-hammered;
  * a challenge is classified ONCE, gap-rowed, and the run stops - never routed
    around. A server/transport error is a failed read, gap-rowed.

Reads ride the treated worksafe lane (the browser freshness lane, Arthur's
2026-11-25 lift); each page lands by hash through the estate's own landing
wrapper (support.docstore.landing.land), so the manifest rows are exactly the
worksafe collector's shape.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["DISPLAY"] = os.environ.get("QV4_DISPLAY") or ":99"
# force the estate's browser cache (the box also has a stale /opt/hermes/.playwright)
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/opt/data/.cache/ms-playwright"

from support import db                                    # noqa: E402
from support.docstore.landing import land, path_for       # noqa: E402
import stealth_fresh as sf                                # noqa: E402

SOURCE = "worksafe"
HOST = "www.worksafe.govt.nz"
BASE = "https://www.worksafe.govt.nz/laws-and-regulations/enforceable-undertakings/accepted-enforceable-undertakings/"
GAPS = "/opt/data/querynz-estate/gaps/worksafe_undertakings.jsonl"
META = "/opt/data/querynz-estate/sources/worksafe/undertakings_gather_meta.jsonl"

PAUSE_S = 5.0
REST_S = 60.0
STOP_AFTER_FAILURES = 3
SERVER_ERRORS = (500, 502, 503, 504)

# the 5 undertaking pages, per the ask (listed_on in brackets)
UNDERTAKINGS = [
    ("metropolitan-waste-waikato-limited", "2017-10-06"),
    ("directionz-ltd", "2017-10-11"),
    ("airtech-limited", "2018-03-26"),
    ("nz-hot-house-group-limited-nzhh", "2018-05-02"),
    ("rcf-trading-limited", "2025-12-19"),
]
# the list page and its pagination (the listing that names the 5)
LISTINGS = [BASE, BASE + "?start=20", BASE + "?start=40", BASE + "?start=60"]


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def gap_row(url, reason, status):
    row = {"source": HOST, "url": url, "reason": reason, "status": status, "at": now_iso()}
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


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-s", type=float, default=900)
    a = ap.parse_args(argv)
    t0 = time.monotonic()
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    try:
        conn._raw.execute("PRAGMA busy_timeout=30000")
    except Exception:  # noqa: BLE001
        pass

    out = {"requests": 0, "undertakings_landed": 0, "undertakings_held": 0,
           "listings_landed": 0, "listings_held": 0, "failed": 0,
           "stops": [], "stopped": "end", "landed_shas": []}
    failures = 0

    from patchright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=os.environ.get("HOME", "/tmp") + "/.ws-undertakings-ctx",
            headless=False, proxy=sf.proxy_config())
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()

        def fetch(url):
            """One page fetched once, whole, from the browser lane. Returns
            (body, hdr, why): why non-empty on a challenge or transport stop."""
            nonlocal failures
            if time.monotonic() - t0 >= a.budget_s:
                out["stopped"] = "budget spent"
                return None, {}, "budget"
            time.sleep(PAUSE_S if not failures else REST_S)
            out["requests"] += 1
            try:
                resp = pg.goto(url, timeout=45000, wait_until="domcontentloaded")
            except Exception as exc:                       # noqa: BLE001
                failures += 1
                out["failed"] += 1
                gap_row(url, "error", f"transport:{type(exc).__name__}")
                return None, {}, "transport"
            for _ in range(6):                             # a challenge must clear itself
                why = sf.challenged(pg)
                if not why:
                    break
                pg.wait_for_timeout(2500)
            why = sf.challenged(pg)
            if why:
                # a challenge: classify once, gap-row it, and stop - never route around
                out["failed"] += 1
                return None, {}, "challenge:" + why
            pg.wait_for_timeout(1200)                      # let the DOM settle
            body = pg.content().encode("utf-8", "replace")
            hdr = {}
            try:
                h = dict(resp.headers) if resp is not None else {}
                hdr = {"status": resp.status if resp is not None else None,
                       "final_url": resp.url if resp is not None else url,
                       "content_type": h.get("content-type"),
                       "content_length": h.get("content-length"),
                       "last_modified": h.get("last-modified"),
                       "etag": h.get("etag")}
            except Exception:                              # noqa: BLE001
                pass
            failures = 0
            return body, hdr, ""

        def do(kind, url, listed_on=None):
            nonlocal failures
            body, hdr, why = fetch(url)
            if body is None:
                if why.startswith("challenge:"):
                    out["stops"].append(f"{url}: {why[10:]}")
                    out["stopped"] = "stopped: a challenge page was served"
                    return False
                if why == "transport":
                    if failures >= STOP_AFTER_FAILURES:
                        out["stops"].append(f"{url}: transport, {failures} in a row")
                        out["stopped"] = "stopped: transport failures in a row"
                    return False
                return False
            final_host = ""
            try:
                from urllib.parse import urlparse
                final_host = urlparse(hdr.get("final_url") or url).netloc
            except Exception:                              # noqa: BLE001
                pass
            if final_host and final_host != HOST:
                gap_row(url, "error", f"off-host-redirect:{final_host}")
                out["failed"] += 1
                out["stops"].append(f"{url}: redirected off host")
                out["stopped"] = "stopped: off-host redirect"
                return False
            ref, new = land(body, name=url, source=SOURCE, conn=conn,
                            name_kind="url", content_type="text/html")
            path = path_for(ref.sha256)
            meta_row(url, hdr, ref, path)
            out["landed_shas"].append({"url": url, "sha256": ref.sha256,
                                       "size": ref.size, "new": new,
                                       "listed_on": listed_on})
            if kind == "listing":
                out["listings_landed" if new else "listings_held"] += 1
            else:
                out["undertakings_landed" if new else "undertakings_held"] += 1
            return True

        # 1. the listing pages that name the items
        for u in LISTINGS:
            if out["stopped"] in ("budget spent",) or out["stopped"].startswith("stopped:"):
                break
            do("listing", u)
        # 2. the 5 undertaking pages
        for slug, listed_on in UNDERTAKINGS:
            if out["stopped"] == "budget spent" or out["stopped"].startswith("stopped:"):
                break
            do("undertaking", BASE + slug + "/", listed_on)

        ctx.close()
    conn.close()
    out["seconds"] = round(time.monotonic() - t0, 1)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
