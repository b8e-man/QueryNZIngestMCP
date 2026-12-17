import json, os
CH = "/opt/data/qnz-mcp/channel"
b = json.load(open(os.path.join(CH, "bodies", "7ad8f21163d82900ef248ab787b2b1e9986af127d7f330f01fd11db175b2c80e")))
for k, urls in b["pages"].items():
    print("==", k)
    for u in urls:
        print("  ", u)
