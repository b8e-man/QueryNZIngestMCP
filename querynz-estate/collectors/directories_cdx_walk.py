#!/usr/bin/env python3
"""Wayback CDX domain walks: matchType=domain, all years, every row whole
(urlkey, timestamp, original, mimetype, statuscode, digest, length), for
whitepages.co.nz, yellow.co.nz, yellowpages.co.nz. Budget: <=200 CDX index
pages/night (one page read = one GET; each page response lands whole as a
document, kind=cdx-rows). Pagination state per host so the walk resumes.
Archive politeness: 5 s floor (their guidance is ~1 rps; honoured upward).

Modes:
  nightly            the budgeted domain walk (default), resumes per host
  --url URL          one-off exact-match CDX row set for one URL (sample mode;
                     lands every row of that URL whole)
"""
import sys
from urllib.parse import quote

sys.path.insert(0, "/opt/data/scripts")
import directories_lib as dl

CDX_BASE = "https://web.archive.org/cdx/search/cdx"


def cdx_url(host=None, page=None, numpages=False, exact_url=None):
    if exact_url:
        u = CDX_BASE + "?url=" + quote(exact_url, safe="") + "&matchType=exact"
        u += "&fl=" + dl.CDX_FL
    else:
        u = CDX_BASE + "?url=" + quote(host, safe="") + "&matchType=domain"
        # showNumPages=true must NOT carry fl: with fl the API answers a
        # placeholder dash row (b'- - - - - - -') instead of the page count.
        if not numpages:
            u += "&fl=" + dl.CDX_FL
    if numpages:
        u += "&showNumPages=true"
    elif page is not None:
        u += "&page=%d" % page
    return u


def fetch_cdx(url, corpus, purpose):
    r = dl.http_get(url, purpose, corpus)
    if dl.looks_challenged(r):
        dl.ledger("web.archive.org", url, dl.looks_challenged(r), r["status"], note=purpose)
        return None
    if not r["ok"] or r["status"] != 200:
        dl.ledger("web.archive.org", url, "http-%s" % r["status"], r["status"], note=purpose)
        return None
    return r


def land_rows(corpus, url, r, extra):
    kind = "cdx-rows"
    body = r["body"]
    n = len([l for l in body.splitlines() if l.strip()])
    extra = dict(extra)
    extra["cdx_rows"] = n
    extra["cdx_fields"] = dl.CDX_FL
    return dl.land(corpus, kind, url, r, extra), n


def nightly(budget_total=200):
    per_corpus = {"whitepages.co.nz": "whitepages",
                  "yellow.co.nz": "yellow",
                  "yellowpages.co.nz": "yellow"}
    remaining = budget_total
    for host in dl.CDX_HOSTS:
        if remaining <= 0:
            break
        corpus = per_corpus[host]
        st = dl.load_state(corpus, "cdx_walk_%s.json" % host,
                           {"pages_done": 0, "num_pages": None})
        if st.get("num_pages") is None:
            r = fetch_cdx(cdx_url(host, numpages=True), corpus, "cdx-numpages")
            if r is None:
                continue
            try:
                st["num_pages"] = int(r["body"].decode().strip())
            except Exception:
                dl.ledger("web.archive.org", cdx_url(host, numpages=True),
                          "numpages-unparseable", r["status"], note="cdx-walk")
                continue
            print("%s: CDX num_pages=%d" % (host, st["num_pages"]))
        done = st["pages_done"]
        total = st["num_pages"]
        while done < total and remaining > 0:
            u = cdx_url(host, page=done)
            r = fetch_cdx(u, corpus, "cdx-walk")
            remaining -= 1
            if r is None:
                # failed read logged; do NOT retry hard this night — move on
                done += 1
                st["pages_done"] = done
                dl.save_state(corpus, "cdx_walk_%s.json" % host, st)
                continue
            row, n = land_rows(corpus, u, r, {"host": host, "page": done,
                                              "matchType": "domain"})
            if not row.get("dedup"):
                print("%s page %d/%d landed: %s (%d rows)" % (host, done + 1, total,
                                                              row["sha256"], n))
            done += 1
            # durable per-page state: a killed run resumes at the page it
            # reached, never re-fetching pages already walked
            st["pages_done"] = done
            dl.save_state(corpus, "cdx_walk_%s.json" % host, st)
        st["pages_done"] = done
        dl.save_state(corpus, "cdx_walk_%s.json" % host, st)
        print("%s: %d/%d pages done" % (host, done, total))
    print("cdx nightly done, pages used: %d" % (budget_total - remaining))


def sample(exact_url, corpus):
    u = cdx_url(exact_url=exact_url)
    r = fetch_cdx(u, corpus, "cdx-sample")
    if r is None:
        print("cdx sample failed (see ledger)")
        return None
    row, n = land_rows(corpus, u, r, {"matchType": "exact", "sample_for": corpus})
    print("cdx sample landed: %s (%d rows, %d bytes)%s"
          % (row.get("sha256"), n, row.get("size", 0), " [dedup]" if row.get("dedup") else ""))
    return row


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--url":
        corpus = sys.argv[3] if len(sys.argv) > 3 else "whitepages"
        row = sample(sys.argv[2], corpus)
        return 0 if row else 1
    nightly(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
    return 0


if __name__ == "__main__":
    sys.exit(main())
