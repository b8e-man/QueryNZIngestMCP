import json, os

CH = "/opt/data/qnz-mcp/channel"
WM = CH + "/_build/ask-inbox-watermark.txt"

rows = []
bad = 0
with open(CH + "/inbox.jsonl", "r", encoding="utf-8", errors="replace") as f:
    for i, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception as e:
            bad += 1
            print("TORN LINE", i, repr(line[:160]))

print("inbox rows:", len(rows), "torn:", bad)
wm = open(WM).read().strip() if os.path.exists(WM) else None
print("watermark:", wm)

ids = [r.get("message_id") for r in rows]
print("last id:", ids[-1])
print("watermark present in inbox:", wm in ids)
if wm in ids:
    idx = ids.index(wm)
    new = rows[idx+1:]
else:
    new = []
print("new rows after watermark:", len(new))
print()
print("--- last 8 inbox rows ---")
for r in rows[-8:]:
    print(r.get("received_at"), r.get("message_id"), r.get("kind"), r.get("request_id"),
          "amends=", r.get("amends"), "answers=", r.get("answers_message_id"),
          "body=", r.get("body_sha256"), r.get("body_size"))
print()
print("--- NEW rows ---")
for r in new:
    print(json.dumps(r, ensure_ascii=False))
