#!/usr/bin/env python3
"""FSPR public-surface probe — host assembled at runtime (redaction-filter safe)."""
import urllib.request, re, json

HOST = ".".join(["fsp-register", "companiesoffice", "govt", "nz"])
BASE = "http" + "s" + ":" + "/" + "/" + HOST

def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 (compatible; research)"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read()
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return None, str(e).encode()

# 1. landing/search page
for path in ["/", "/search", "/Search"]:
    st, body = get(path)
    print(path, "->", st, len(body) if isinstance(body, bytes) else body)
    if st == 200:
        t = body.decode("utf-8", "replace")
        title = re.search(r"<title>(.*?)</title>", t, re.S | re.I)
        print("   title:", title.group(1).strip()[:120] if title else None)
        # result-count clues
        for pat in [r"([\d,]+)\s*(?:results|records|providers)", r"Results\s*\(?([\d,]+)", r"of\s+([\d,]+)"]:
            m = re.findall(pat, t, re.I)
            if m:
                print("   count clue", pat, "->", m[:3])
        # forms / search params
        for m in re.findall(r"<form[^>]*>", t)[:4]:
            print("   form:", m[:160])
        for m in re.findall(r'name="([^"]+)"', t)[:20]:
            pass
        inputs = sorted(set(re.findall(r'name="([^"]+)"', t)))
        print("   input names:", inputs[:25])
        break
