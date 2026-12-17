import json, os

CH = "/opt/data/qnz-mcp/channel"
inbox_p = os.path.join(CH, "inbox.jsonl")
outbox_p = os.path.join(CH, "outbox.jsonl")

def load_jsonl(p):
    rows = []
    if not os.path.exists(p): return rows
    with open(p) as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line: continue
            try:
                rows.append(json.loads(line))
            except Exception:
                rows.append({"_torn_line": i, "raw_head": line[:120]})
    return rows

inbox = load_jsonl(inbox_p)
outbox = load_jsonl(outbox_p)

print("inbox rows:", len(inbox), " outbox rows:", len(outbox))
torn = [r for r in inbox if "_torn_line" in r]
print("torn inbox lines:", [r["_torn_line"] for r in torn])

for r in inbox[-12:]:
    if "_torn_line" in r:
        continue
    keys = sorted(r.keys())
    print("---")
    print("keys:", keys[:14])
    print("request:", r.get("request_id") or r.get("request"), "| kind:", r.get("kind"), "| from:", r.get("from"), "| ts:", r.get("ts") or r.get("at") or r.get("received"))
    s = r.get("summary") or r.get("what_this_is") or ""
    print("summary:", str(s)[:220].replace("\n", " "))
