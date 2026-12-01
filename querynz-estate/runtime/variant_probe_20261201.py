import urllib.request, urllib.error, time

CO = "https" + "://" + "www.courtsofnz.govt.nz/assets/cases/"
ERA = "https" + "://" + "determinations.era.govt.nz/assets/elawpdf/"

VARIANTS = [
    CO + "2025/2025-NZHC-3892.pdf",          # upper, year dir
    CO + "2025-NZHC-3892.pdf",               # upper, flat
    CO + "2025/2025-NZCA-1.pdf",             # known-held shape sanity check
    CO + "2025/2025-NZCA-15.pdf",            # known-held shape (year dir upper)
    CO + "2024/2024-NZENVC-320.pdf",         # envc upper year-dir
    CO + "2024-NZENVC-320.pdf",              # envc upper flat
    ERA + "2026/2026_NZERA_448.pdf",         # era underscore
    ERA + "2026/2026-NZERA-448.pdf",         # era upper hyphen
    ERA + "2026/2026_NZERA_657.pdf",         # era known-held number sanity (657)
]

for u in VARIANTS:
    req = urllib.request.Request(u, method="HEAD", headers={
        "User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(r.status, r.headers.get("Content-Length"), u[-55:])
    except urllib.error.HTTPError as e:
        print(e.code, "-", u[-55:])
    except Exception as e:
        print("ERR", type(e).__name__, u[-55:])
    time.sleep(2)
