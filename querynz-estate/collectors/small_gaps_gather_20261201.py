"""estate-small-gaps@2026-11-30 gather: S1/S5 hansard day PDFs, S8 companies
office statistics, S9 fma case pages. Whole-as-fetched, polite pacing, gap
rows for every failed read. Output: small-gaps-gather-20261201.json."""
import sys, os, json, time, hashlib, urllib.request, urllib.error

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["QV4_LIVE"] = os.environ.get("QV4_LIVE") or "1"

REPORT_F = "/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-gather-20261201.json"
REPORT = {"s1_s5_hansard": {}, "s8_companies_office": {}, "s9_fma": {}}
if os.path.exists(REPORT_F):
    REPORT.update(json.load(open(REPORT_F)))  # resume: never re-probe a done key
GAPS = "/opt/data/querynz-estate/gaps/small_gaps_20261201.jsonl"

def gap(source, url, reason):
    with open(GAPS, "a") as f:
        f.write(json.dumps({"source": source, "url": url, "reason": reason,
                            "status": "open", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")

# ── S1 + S5: hansard day PDFs (reuse the lane's own module) ──────────────────
sys.path.insert(0, "/opt/data/parliament-scraper")
import hansard_debates as hd

DATES = {"s1": ["2024-12-11", "2024-12-12", "2024-12-13"],
         "s5": ["2025-03-26", "2025-05-07", "2025-05-08", "2025-05-23",
                "2025-05-24", "2025-06-25", "2025-09-17", "2025-11-19",
                "2025-11-20", "2025-11-21", "2025-12-10", "2025-12-11",
                "2025-12-12"]}

done = hd.done_urls()
state = hd.load_json(hd.STATE_F, {"not_sitting": []})
os.makedirs(hd.RAW_DIR, exist_ok=True)

for sect, dates in DATES.items():
    for ds in dates:
        if ds in REPORT["s1_s5_hansard"]:
            continue
        url = hd.URL.format(d=ds)
        if url in done:
            REPORT["s1_s5_hansard"][ds] = {"result": "held", "via": "earlier run"}
            print("HAN", ds, "held", flush=True)
            continue
        st, body = hd.fetch_pdf(url)
        if st == 404:
            if ds not in state["not_sitting"]:
                state["not_sitting"].append(ds)
                hd.save_json(hd.STATE_F, state)
            REPORT["s1_s5_hansard"][ds] = {"result": "no pdf at source", "status": 404}
            print("HAN", ds, 404, flush=True)
            gap("hansard", url, "day pdf 404 at source")
            continue
        if st != 200 or body[:5] != b"%PDF-":
            REPORT["s1_s5_hansard"][ds] = {"result": "failed read", "status": st}
            print("HAN", ds, "ERR", st, flush=True)
            gap("hansard", url, f"fetch status {st}")
            continue
        raw_path = os.path.join(hd.RAW_DIR, f"hansard_{ds}.pdf")
        with open(raw_path, "wb") as f:
            f.write(body)
        text, page_count = hd.extract_text(raw_path)
        rec = {"url": url, "sitting_date": ds, "title": f"Hansard {ds}",
               "sha256": hashlib.sha256(body).hexdigest(), "fetched_at": hd.now_iso(),
               "http_status": 200, "raw_file": f"raw/hansard_{ds}.pdf",
               "bytes": len(body), "page_count": page_count, "text": text,
               "word_count": len(text.split())}
        with open(hd.OUT_F, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        REPORT["s1_s5_hansard"][ds] = {"result": "landed", "bytes": len(body),
                                       "page_count": page_count, "sha256": rec["sha256"]}
        print("HAN", ds, "landed", len(body), flush=True)

# ── S9: fma case pages via the estate fetch path ─────────────────────────────
sys.path.insert(0, "/opt/data/querynz-estate/runtime")
import support.fetchgate as fg
from support import db
from support.docstore.landing import land

conn = db.connect(db.OWNER_KEY, "querynz_v4")

FMA = ["https" + "://" + "www.fma.govt.nz" + p for p in (
    "/about-us/enforcement/cases/eoin-malcolm-miller-johnson/",
    "/about-us/enforcement/cases/viaduct-capital-and-mutual-finance-case/",
    "/about-us/enforcement/cases/syndicated-trusts-limited-stop-order/")]

for u in FMA:
    if u in REPORT["s9_fma"]:
        continue
    try:
        f = fg.open_url(u)
    except Exception as e:
        REPORT["s9_fma"][u] = {"result": "failed read", "err": type(e).__name__ + ": " + str(e)[:100]}
        gap("fma", u, type(e).__name__)
        print("FMA", u, "ERR", type(e).__name__, flush=True)
        continue
    st = getattr(f, "status", None)
    if st != 200:
        REPORT["s9_fma"][u] = {"result": "failed read", "status": st}
        gap("fma", u, f"HTTP {st}")
        print("FMA", u, st, flush=True)
        continue
    body = f.body if isinstance(f.body, bytes) else f.body.encode("utf-8", "replace")
    ref, new = land(body, name=u, source="fma", conn=conn, name_kind="url", content_type="text/html")
    REPORT["s9_fma"][u] = {"result": "landed" if new else "already held",
                           "sha256": ref.sha256, "bytes": len(body)}
    print("FMA", u, "landed" if new else "held", len(body), flush=True)
    time.sleep(5)

# ── S8: companies office statistics (whole as fetched + response metadata) ──
CO_HOST = "https" + "://" + "www.companiesoffice.govt.nz"
CO_PATHS = [
    "/assets/companies-office/company-statistics/monthly-company-statistics-since-2001.csv",
    "/assets/companies-office/company-statistics/yearly-company-statistics-since-2001.csv",
    "/insights-and-articles/latest-company-statistics/"]
META_F = "/opt/data/querynz-estate/sources/companies_office_statistics/gather_meta.jsonl"

for p in CO_PATHS:
    if p in REPORT["s8_companies_office"]:
        continue
    u = CO_HOST + p
    req = urllib.request.Request(u, headers={"User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            body = r.read()
            meta = {"url": u, "status": r.status, "content_type": r.headers.get("Content-Type"),
                    "content_length": r.headers.get("Content-Length"),
                    "last_modified": r.headers.get("Last-Modified"), "etag": r.headers.get("ETag"),
                    "final_url": r.url,
                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    except Exception as e:
        REPORT["s8_companies_office"][p] = {"result": "failed read", "err": type(e).__name__ + ": " + str(e)[:100]}
        gap("companies_office_statistics", u, type(e).__name__)
        print("CO", p, "ERR", type(e).__name__, flush=True)
        time.sleep(5)
        continue
    ct = meta["content_type"].split(";")[0].strip() if meta["content_type"] else "application/octet-stream"
    ref, new = land(body, name=u, source="companies_office_statistics", conn=conn, name_kind="url", content_type=ct)
    meta["sha256"] = ref.sha256
    meta["bytes"] = len(body)
    os.makedirs(os.path.dirname(META_F), exist_ok=True)
    with open(META_F, "a") as mf:
        mf.write(json.dumps(meta) + "\n")
    REPORT["s8_companies_office"][p] = {"result": "landed" if new else "already held",
                                        "sha256": ref.sha256, "bytes": len(body),
                                        "last_modified": meta["last_modified"], "etag": meta["etag"]}
    print("CO", p, "landed" if new else "held", len(body), flush=True)
    time.sleep(5)  # robots crawl-delay 5s

json.dump(REPORT, open("/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-gather-20261201.json", "w"), indent=1)
print("GATHER DONE")
