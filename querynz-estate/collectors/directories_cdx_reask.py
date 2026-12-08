#!/usr/bin/env python3
"""Spaced re-ask for CDX index pages that failed with http-503/504 under
archive.org rate-limiting and were gap-ledgered by the walk. The walk counts
a failed page as done (it does not retry hard), so recovery lives here: one
re-ask per page per wave (>=7 days between asks of the same address — "a
listed URL is never re-hammered"), slow-paced, budgeted.

Success lands the page whole as kind=cdx-rows (same shape as the walk's
pages, extra carries reask: true) and closes the gap with one ledger row
(status=closed). A failed re-ask writes NO new gap row (one row per gap,
ever) — only the per-URL reask stamp advances.

Budget: <=50 re-asks/night by default (state: cdx_reask_state.json per
corpus: {url: last_reask_iso}).
"""
import json
import sys
from urllib.parse import urlparse

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

PURPOSE = "cdx-reask"
WAVE_DAYS = 7
DEFAULT_BUDGET = 50

HOST_CORPUS = {"whitepages.co.nz": "whitepages",
               "yellow.co.nz": "yellow",
               "yellowpages.co.nz": "yellow"}


def ledger_reaskable():
    """url -> corpus for ledgered CDX page failures (http-503/504, note=cdx-walk)."""
    out = {}
    try:
        with open(dl.GAPS) as f:
            for line in f:
                try:
                    row = dl.loads(line) if hasattr(dl, "loads") else __import__("json").loads(line)
                except Exception:
                    continue
                if row.get("source") != "web.archive.org":
                    continue
                if row.get("note") != "cdx-walk":
                    continue
                if row.get("reason") not in ("http-503", "http-504"):
                    continue
                url = row.get("url", "")
                if "page=" not in url:
                    continue
                host = (urlparse(url).hostname or "").removeprefix("www.")
                # the ledgered URL is an archive URL; the target host is in
                # its query, so recover corpus from the url= parameter
                for h, c in HOST_CORPUS.items():
                    if h in url:
                        out[url] = c
                        break
    except FileNotFoundError:
        pass
    return out


def main():
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_BUDGET
    targets = ledger_reaskable()
    print("%d ledgered CDX page failures eligible for re-ask" % len(targets))
    used = landed = failed = recent = 0
    # group by corpus so each corpus's state saves once
    for corpus in sorted(set(targets.values())):
        if used >= budget:
            break
        st = dl.load_state(corpus, "cdx_reask_state.json", {})
        urls = [u for u, c in targets.items() if c == corpus]
        for u in urls:
            if used >= budget:
                break
            last = st.get(u)
            if last:
                from datetime import datetime, timezone
                try:
                    age = (datetime.now(timezone.utc)
                           - datetime.fromisoformat(last)).days
                except Exception:
                    age = WAVE_DAYS
                if age < WAVE_DAYS:
                    recent += 1
                    continue
            r = dl.http_get(u, PURPOSE, corpus)
            used += 1
            st[u] = dl.now_iso()
            if dl.looks_challenged(r) or not r["ok"] or r["status"] != 200:
                failed += 1
                continue
            body = r["body"]
            n = len([l for l in body.splitlines() if l.strip()])
            extra = {"host": next((h for h in HOST_CORPUS if h in u), ""),
                     "matchType": "domain", "reask": True,
                     "cdx_rows": n, "cdx_fields": dl.CDX_FL}
            row = dl.land(corpus, "cdx-rows", u, r, extra)
            if not row.get("dedup"):
                landed += 1
                print("re-ask landed %s: %d rows -> %s" % (u[-40:], n, row["sha256"]))
            dl.ledger("web.archive.org", u, "reask-landed", "closed", note="cdx-reask")
        dl.save_state(corpus, "cdx_reask_state.json", st)
    print("cdx re-ask done: %d asked, %d landed, %d failed, %d in-wave skipped"
          % (used, landed, failed, recent))
    return 0


if __name__ == "__main__":
    sys.exit(main())
