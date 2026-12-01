"""S9 classify: one browser-leg probe of the first fma case page (worksafe's
recipe) + wayback CDX for all three. Diagnosis only — no landing."""
import os, sys, json, time, urllib.request

os.environ["QV4_SOURCES"] = os.environ.get("QV4_SOURCES") or "/opt/data/querynz-estate/sources"
os.environ["QV4_DOCS"] = os.environ.get("QV4_DOCS") or "/opt/data/querynz-estate/store"
os.environ["DISPLAY"] = os.environ.get("QV4_DISPLAY") or ":99"
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/opt/data/.cache/ms-playwright"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stealth_fresh as sf  # noqa: E402

HOST = "https" + "://" + "www.fma.govt.nz"
PAGES = ["/about-us/enforcement/cases/eoin-malcolm-miller-johnson/",
         "/about-us/enforcement/cases/viaduct-capital-and-mutual-finance-case/",
         "/about-us/enforcement/cases/syndicated-trusts-limited-stop-order/"]
out = {"browser_leg": {}, "wayback": {}}

# wayback CDX: archived copies (URL-escaped via quote at call time)
from urllib.parse import quote  # noqa: E402
for p in PAGES:
    u = HOST + p
    cdx = ("https" + "://" + "web.archive.org/cdx/search/cdx?url="
           + quote(u, safe="") + "&output=json&limit=5&filter=statuscode:200")
    try:
        with urllib.request.urlopen(urllib.request.Request(cdx, headers={
                "User-Agent": "QueryNZIngest/1.0 (estate collection; polite)"}), timeout=30) as r:
            rows = json.loads(r.read())
        out["wayback"][u] = {"snapshots": len(rows) - 1 if rows else 0,
                             "first": rows[1][1] if rows and len(rows) > 1 else None,
                             "last": rows[-1][1] if rows and len(rows) > 1 else None}
    except Exception as e:
        out["wayback"][u] = {"err": type(e).__name__ + ": " + str(e)[:80]}
    print("CDX", p, out["wayback"][u], flush=True)
    time.sleep(2)

# browser leg on the FIRST page only (one probe per class)
from patchright.sync_api import sync_playwright  # noqa: E402
u0 = HOST + PAGES[0]
with sync_playwright() as pw:
    ctx = pw.chromium.launch_persistent_context(
        user_data_dir=os.environ.get("HOME", "/tmp") + "/.fma-classify-ctx",
        headless=False, proxy=sf.proxy_config())
    pg = ctx.pages[0] if ctx.pages else ctx.new_page()
    try:
        resp = pg.goto(u0, timeout=60000, wait_until="domcontentloaded")
        time.sleep(3)
        body = pg.content()
        out["browser_leg"][u0] = {
            "status": resp.status if resp else None,
            "title": pg.title()[:100],
            "content_len": len(body),
            "has_incident_marker": ("_Incapsula" in body) or ("Request unsuccessful" in body),
            "looks_real": ("enforcement" in body.lower() and len(body) > 20000),
        }
    except Exception as e:
        out["browser_leg"][u0] = {"err": type(e).__name__ + ": " + str(e)[:120]}
    ctx.close()

print("BROWSER", json.dumps(out["browser_leg"], indent=1), flush=True)
json.dump(out, open("/opt/data/querynz-estate/gap-audit-2026-11-21/fma-classify-20261201.json", "w"), indent=1)
print("CLASSIFY DONE")
