import json, sys
p = "/opt/data/qnz-mcp/channel/bodies/80b2c8a6d37d1f4efe3940829937be80217de8f2ad170feb5fce3285c1bb9c8d"
d = json.load(open(p))
print("TOP KEYS:", list(d.keys()))
for k in ("request_id", "kind", "amends", "re"):
    if k in d:
        print(k, "=", d[k])
# print any dict/list values shallowly
for k, v in d.items():
    if isinstance(v, dict):
        print("\n--", k, "keys:", list(v.keys()))
        for kk, vv in list(v.items())[:12]:
            s = json.dumps(vv)
            print("   ", kk, "=", s[:400])
    elif isinstance(v, list):
        print("\n--", k, "list len", len(v), "first:", json.dumps(v[:2])[:600])
    elif isinstance(v, str) and len(v) < 2500:
        print("\n--", k, ":\n", v[:2000])
