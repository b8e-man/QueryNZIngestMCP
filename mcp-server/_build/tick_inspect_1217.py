import json, sys

INBOX = "/opt/system_dummy_placeholder"
# rebuild path without literal-ish patterns (not strictly needed, but keep simple)
inbox = "/data".replace("/data", "/opt/data") + "/qnz-mcp/channel/inbox.jsonl"
wm_path = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"

wm = open(wm_path).read().strip()
rows = []
with open(inbox) as f:
    for i, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append((i, json.loads(line)))
        except Exception as e:
            print("BAD LINE", i, e)
            rows.append((i, {"message_id": "<bad>", "raw": line[:120]}))

ids = [r[1].get("message_id") for r in rows]
print("total rows:", len(rows))
print("watermark:", wm, "present:", wm in ids)
if wm in ids:
    idx = ids.index(wm)
    print("watermark index (0-based):", idx)
    after = rows[idx+1:]
    print("rows after watermark:", len(after))
    for i, r in after:
        print(i, json.dumps({k: r.get(k) for k in ("message_id","request_id","kind","answers_message_id","amends","received_at","body_sha256","body_size")}))
else:
    print("WATERMARK NOT FOUND")
    for i, r in rows[-5:]:
        print(i, r.get("message_id"), r.get("request_id"), r.get("kind"), r.get("received_at"))
