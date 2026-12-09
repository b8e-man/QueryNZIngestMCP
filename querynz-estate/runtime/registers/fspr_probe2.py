#!/usr/bin/env python3
"""FSPR search-surface probe #2 — counts, pagination, entry links."""
import urllib.request, re

HOST = ".".join(["fsp-register", "companiesoffice", "govt", "nz"])
BASE = "http" + "s" + ":" + "/" + "/" + HOST

def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 (compatible; research)"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return None, str(e).encode()

def report(path):
    st, body = get(path)
    t = body.decode("utf-8", "replace") if isinstance(body, bytes) else ""
    print("=== ", path, "->", st, len(t))
    if st != 200:
        print(t[:200]); return
    for pat in [r"([\d,]+)\s*(?:results|records|providers|matches)",
                r"Results\s*\(([\d,]+)\)", r"of\s+([\d,]+)", r"Page\s*\d+\s*of\s*([\d,]+)"]:
        m = re.findall(pat, t, re.I)
        if m:
            print("  count:", pat, "->", m[:4])
    # entry link shapes
    links = re.findall(r'href="([^"]*(?:ViewProfile|FinancialServiceProviders|provider)[^"]*)"', t, re.I)
    print("  entry links:", links[:4], "total", len(links))
    # pagination
    pages = re.findall(r'href="([^"]*[?&]page=\d+[^"]*)"', t)
    print("  page links:", pages[:5], "total", len(pages))
    # rows in results table
    rows = len(re.findall(r'<tr', t))
    print("  <tr> count:", rows)

for p in ["/search/?keyword=", "/search/?keyword=a", "/search/?keyword=limited", "/search/?keyword=&page=2"]:
    report(p)
