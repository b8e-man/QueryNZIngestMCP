import json

ask = json.load(open("/opt/data/qnz-mcp/channel/bodies/7ad8f21163d82900ef248ab787b2b1e9986af127d7f330f01fd11db175b2c80e"))
fma_urls = ask["pages"]["estate-fma (FMA enforcement cases, 17)"]
ws_urls = [u for k, us in ask["pages"].items() if "WorkSafe" in k or "worksafe" in k for u in us]
print("keys:", list(ask["pages"].keys()))

rows = [json.loads(l) for l in open("/opt/data/querynz-estate/sources/fma/manifest.jsonl") if l.strip()]
have = {}
for r in rows:
    u = r.get("name") or r.get("url") or r.get("original") or ""
    for a in fma_urls:
        if u == a or u.replace("https://www.fma.govt.nz", "") in a or a.rstrip("/") == u.rstrip("/"):
            have.setdefault(a, []).append((u, r.get("fetched_at") or r.get("ts"), r.get("sha256", "")[:12], r.get("bytes") or r.get("size")))

print("FMA asked:", len(fma_urls), "covered:", len(have))
for a in fma_urls:
    if a in have:
        print("  OK  ", a, have[a][0])
    else:
        print("  MISS", a)

# worksafe rows landed by the rescue just now
ws_rows = [json.loads(l) for l in open("/opt/data/querynz-estate/sources/worksafe/manifest.jsonl")] if __import__("os").path.exists("/opt/data/querynz-estate/sources/worksafe/manifest.jsonl") else []
print()
print("worksafe manifest rows:", len(ws_rows))
for a in ws_urls:
    hit = [r for r in ws_rows if a.rstrip("/") in ((r.get("name") or "") + (r.get("url") or ""))]
    print(("  OK  " if hit else "  MISS"), a, hit[0].get("fetched_at") if hit else "")
