import json, os

INBOX = "/opt/data/qnz-mcp/channel/inbox.jsonl"
WM = "/opt/data/qnz-mcp/channel/_build/ask-inbox-watermark.txt"

wm = open(WM).read().strip() if os.path.exists(WM) else ""
lines = [l for l in open(INBOX).read().splitlines() if l.strip()]
print("total lines:", len(lines), "watermark:", wm)

idx = None
for i, l in enumerate(lines):
    try:
        o = json.loads(l)
    except Exception as e:
        print("TORN/BAD line", i + 1, e)
        continue
    if o.get("message_id") == wm:
        idx = i
print("watermark index:", (idx + 1) if idx is not None else None)

start = 0 if idx is None else idx + 1
new = lines[start:]
print("new lines:", len(new))
for j, l in enumerate(new):
    o = json.loads(l)
    print(json.dumps({
        "n": j + 1,
        "message_id": o.get("message_id"),
        "received_at": o.get("received_at"),
        "request_id": o.get("request_id"),
        "kind": o.get("kind"),
        "amends": o.get("amends"),
        "answers_message_id": o.get("answers_message_id"),
        "body_sha256": o.get("body_sha256"),
        "body_size": o.get("body_size"),
        "attachments": [a.get("name") for a in (o.get("attachments") or [])],
    }, ensure_ascii=False))
