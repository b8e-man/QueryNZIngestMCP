#!/usr/bin/env python3
"""FSPR probe #4 — what the keyword results page actually contains."""
import urllib.request, re

HOST = ".".join(["fsp-register", "companiesoffice", "govt", "nz"])
BASE = "http" + "s" + ":" + "/" + "/" + HOST

def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 (compatible; research)"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")

base = get("/search/?keyword=")
kw = get("/search/?keyword=limited")

print("base", len(base), "kw", len(kw))
# FSP-number shapes
print("FSP numbers in kw:", re.findall(r"FSP\s*[\d,]{3,}", kw)[:10])
print("FSP numbers in base:", re.findall(r"FSP\s*[\d,]{3,}", base)[:10])
# any /View... links
print("view links:", re.findall(r'href="([^"]*View[^"]*)"', kw)[:6])
# embedded json blobs
blobs = re.findall(r'<script[^>]*type="application/json"[^>]*>(.{0,200})', kw, re.S)
print("json blobs:", len(blobs), [b[:120] for b in blobs[:2]])
# data-* attrs carrying rows
print("data- attrs:", sorted(set(re.findall(r'data-([a-z-]+)=', kw)))[:20])
# what sections differ: count occurrences of likely row markers
for token in ["Register number", "FSP number", "Registration", "entity", "results", "Result"]:
    print(f"'{token}': base={base.count(token)} kw={kw.count(token)}")
# text around first 'FSP' occurrence
i = kw.find("FSP")
print("first FSP context:", kw[max(0,i-100):i+200].replace("\n"," ") if i>=0 else "none")
