import json, hashlib, os

def load(p):
    rows = []
    for l in open(p):
        l = l.strip()
        if l:
            rows.append(json.loads(l))
    return rows

ask = json.load(open("/opt/data/qnz-mcp/channel/bodies/7ad8f21163d82900ef248ab787b2b1e9986af127d7f330f01fd11db175b2c80e"))
fma_urls = ask["pages"]["estate-fma (FMA enforcement cases, 17)"]
ws_urls = ask["pages"]["estate-worksafe (accepted enforceable undertakings, 5)"]

def check(corpus, urls):
    rows = load(f"/opt/data/querynz-estate/sources/{corpus}/manifest.jsonl")
    print(f"== {corpus}: {len(rows)} manifest rows")
    for a in urls:
        hits = [r for r in rows if any(u.get("url", "").rstrip("/") == a.rstrip("/") for u in r.get("urls", []))]
        if not hits:
            print("  MISS", a)
            continue
        r = hits[0]
        f = r.get("file")
        size = r.get("size")
        ct = r.get("content_type")
        head = b""
        if f and os.path.exists(f):
            with open(f, "rb") as fh:
                head = fh.read(400)
        real = b"<!DOCTYPE" in head or b"<html" in head.lower()
        challenge = b"Incapsula" in head or b"challenge" in head.lower() or size and size < 4000
        print(("  OK  " if real and not challenge else "  SUSPECT "), a)
        print("        size", size, "ct", ct, "landed", r.get("first_landed"), "| head:", head[:80])

check("fma", fma_urls)
check("worksafe", ws_urls)
