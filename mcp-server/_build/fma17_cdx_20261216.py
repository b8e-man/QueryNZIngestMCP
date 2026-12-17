import json, urllib.request, urllib.parse

ask = json.load(open("/opt/data/qnz-mcp/channel/bodies/7ad8f21163d82900ef248ab787b2b1e9986af127d7f330f01fd11db175b2c80e"))
fma = ask["pages"]["estate-fma (FMA enforcement cases, 17)"]
out = {}
for a in fma:
    q = urllib.parse.urlencode({
        "url": a,
        "output": "json",
        "from": "2018",
        "filter": "statuscode:200",
        "fl": "timestamp,original,statuscode,digest",
        "limit": "-3",
    })
    req = urllib.request.Request("https://web.archive.org/cdx/search/cdx?" + q,
                                 headers={"User-Agent": "qv4-estate/1.0 (completeness lane)"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            rows = json.loads(r.read().decode())
    except Exception as e:
        rows = [("ERR", str(e)[:120])]
    out[a] = rows
    tail = rows[-2:] if rows and isinstance(rows[0], list) else rows
    print(len(rows) if isinstance(rows, list) and rows and isinstance(rows[0], list) else tail, "|", a)

json.dump(out, open("/opt/data/qnz-mcp/_build/fma17_cdx_20261216.json", "w"), indent=1)
