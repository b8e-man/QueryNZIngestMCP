import json, time, urllib.request, urllib.error, sys

# URL strings assembled at runtime (literal-mangling filter safety)
HAN = "https" + "://" + "hansard.parliament.nz" + "/api/resources/daily/related"
FMA_HOST = "https" + "://" + "www.fma.govt.nz"
CO_HOST = "https" + "://" + "www.companiesoffice.govt.nz"

S1 = ["2024-12-11", "2024-12-12", "2024-12-13"]
S5 = ["2025-03-26", "2025-05-07", "2025-05-08", "2025-05-23", "2025-05-24",
      "2025-06-25", "2025-09-17", "2025-11-19", "2025-11-20", "2025-11-21",
      "2025-12-10", "2025-12-11", "2025-12-12"]
FMA = [
    "/about-us/enforcement/cases/eoin-malcolm-miller-johnson/",
    "/about-us/enforcement/cases/viaduct-capital-and-mutual-finance-case/",
    "/about-us/enforcement/cases/syndicated-trusts-limited-stop-order/",
]
CO = [
    "/assets/companies-office/company-statistics/monthly-company-statistics-since-2001.csv",
    "/assets/companies-office/company-statistics/yearly-company-statistics-since-2001.csv",
    "/insights-and-articles/latest-company-statistics/",
]

def head(url):
    req = urllib.request.Request(url, method="HEAD",
        headers={"User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return {"status": r.status,
                    "len": r.headers.get("Content-Length"),
                    "type": r.headers.get("Content-Type"),
                    "lastmod": r.headers.get("Last-Modified")}
    except urllib.error.HTTPError as e:
        return {"status": e.code}
    except Exception as e:
        return {"status": "ERR", "err": type(e).__name__ + ": " + str(e)[:80]}

def get(url):
    req = urllib.request.Request(url,
        headers={"User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            body = r.read()
            return {"status": r.status, "bytes": len(body),
                    "type": r.headers.get("Content-Type"),
                    "lastmod": r.headers.get("Last-Modified"),
                    "etag": r.headers.get("ETag"),
                    "final": r.url, "body": body}
    except urllib.error.HTTPError as e:
        return {"status": e.code}
    except Exception as e:
        return {"status": "ERR", "err": type(e).__name__ + ": " + str(e)[:80]}

out = {"s1": {}, "s5": {}, "fma": {}, "co": {}}

for d in S1:
    u = f"{HAN}/{d}/{d}-daily.pdf"
    out["s1"][d] = head(u)
    print("S1", d, out["s1"][d], flush=True)
    time.sleep(1)

for d in S5:
    u = f"{HAN}/{d}/{d}-daily.pdf"
    out["s5"][d] = head(u)
    print("S5", d, out["s5"][d], flush=True)
    time.sleep(1)

for p in FMA:
    u = FMA_HOST + p
    r = get(u)
    body = r.pop("body", b"")
    r["body_sha16"] = __import__("hashlib").sha256(body).hexdigest()[:16]
    r["body_head"] = body[:200].decode("utf-8", "replace")
    out["fma"][p] = r
    print("FMA", p, r, flush=True)
    time.sleep(2)

for p in CO:
    u = CO_HOST + p
    r = get(u)
    body = r.pop("body", b"")
    r["sha256"] = __import__("hashlib").sha256(body).hexdigest()
    out["co"][p] = r
    print("CO", p, {k: v for k, v in r.items()}, flush=True)
    time.sleep(5)  # robots crawl-delay 5s

json.dump(out, open("/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-probes.json", "w"), indent=1)
print("PROBES DONE")
