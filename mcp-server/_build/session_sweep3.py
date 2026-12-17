import json, datetime

p = "/opt/data/qnz-mcp/channel/inbox.jsonl"
with open(p) as f:
    lines = f.read().splitlines()

print("now UTC:", datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
print("torn line 225 head:", lines[224][:200])
print("torn line 225 tail:", lines[224][-200:])

# line 226 full parse
try:
    d = json.loads(lines[225])
    print("line 226:", d.get("request_id"), "|", d.get("received_at"), "|", d.get("kind"))
except Exception as e:
    print("line 226 parse fail:", e)

# also: does line 226's withdraw have a reply?
ob = "/opt/data/qnz-mcp/channel/outbox.jsonl"
hits = []
with open(ob) as f:
    for line in f:
        if "security-tunnel-account" in line:
            try:
                o = json.loads(line)
                hits.append((o.get("message_id"), o.get("amends"), o.get("received_at") or o.get("sent_at")))
            except Exception:
                pass
print("outbox security-tunnel hits:", hits)
