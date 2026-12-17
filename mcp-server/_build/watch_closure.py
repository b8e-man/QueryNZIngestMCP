import json, datetime

BASE = "/opt/data/qnz-agent/../.."  # unused
Q = "/opt/data/qnz-mcp"

inbox = [json.loads(l) for l in open("/opt/data/qnz-mcp/channel/inbox.jsonl") if l.strip()]
outbox = [json.loads(l) for l in open("/opt/data/qnz-mcp/channel/outbox.jsonl") if l.strip()]
status = [json.loads(l) for l in open("/opt/data/qnz-mcp/channel/status.jsonl") if l.strip()]

print("outbox rows:", len(outbox), "status rows:", len(status))
print("outbox keys sample:", sorted(outbox[-1].keys()))

# which in-message-ids are answered?
ans = {}
for m in outbox:
    a = m.get("answers_message_id")
    if a:
        ans.setdefault(a, []).append(m)

# focus on last 10 inbox rows
print("\n--- last 10 inbox rows closure ---")
for r in inbox[-10:]:
    mid = r["message_id"]
    hits = ans.get(mid, [])
    st = [s for s in status if s.get("request_id") == r.get("request_id")]
    print(f"{r['received_at'][:16]} {mid} {r['kind']:8} {r['request_id'][:48]:48} "
          f"outbox_answers={len(hits)} status_rows={len(st)} "
          f"{[h.get('message_id') for h in hits]}")

# also: which request_ids in status, all
print("\n--- status tail 6 ---")
for s in status[-6:]:
    print(json.dumps(s, ensure_ascii=False)[:300])
print("\n--- outbox tail 4 (meta only) ---")
for m in outbox[-4:]:
    print({k: m.get(k) for k in ("message_id", "request_id", "kind", "answers_message_id", "at", "body_size")})
