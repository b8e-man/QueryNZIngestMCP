import json, os
CH = "/opt/data/qnz-mcp/channel"
for sha in ["7ad8f21163d82900ef248ab787b2b1e9986af127d7f330f01fd11db175b2c80e",
            "030dcf5d5604ede3798a3e6a342b7c89d15cad2222dbec61d43e742c34a1b727"]:
    p = os.path.join(CH, "bodies", sha)
    print("=== ", sha[:8])
    if not os.path.exists(p):
        print("  BODY MISSING")
        continue
    b = json.load(open(p))
    print(json.dumps(b, indent=1)[:2500])
