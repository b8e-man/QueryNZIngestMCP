import json, os, hashlib

CH = "/opt/data/qnz-mcp/channel"

outbox = []
with open(os.path.join(CH, "outbox.jsonl")) as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            outbox.append(json.loads(line))
        except json.JSONDecodeError:
            print("TORN OUTBOX LINE:", line[:200])
print("outbox lines:", len(outbox))
print("-- last 6 outbox --")
for d in outbox[-6:]:
    print(d.get("message_id"), d.get("sent_at") or d.get("created_at"), d.get("request_id"))

inbox = []
with open(os.path.join(CH, "inbox.jsonl")) as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            inbox.append(json.loads(line))
        except json.JSONDecodeError:
            print("TORN INBOX LINE:", line[:200])

# reconcile: inbound asks newer than last sweep that have no matching out- reply
reply_reqids = {d.get("request_id") for d in outbox}
reply_amends = set()
for d in outbox:
    b = d.get("body_sha256")
    if b:
        p = os.path.join(CH, "bodies", b)
        if os.path.exists(p):
            try:
                rb = json.load(open(p))
                am = rb.get("amends")
                if am:
                    reply_amends.add(am)
            except Exception:
                pass

print("-- inbound asks with no outbox reply/amend --")
for d in inbox:
    rid = d.get("request_id")
    answered = rid in reply_reqids or rid in reply_amends
    if not answered:
        print(d.get("message_id"), d.get("received_at"), d.get("kind"), rid)

# board mirror last sweep date
board = "/opt/data/querynz-estate/asks-board.md"
if os.path.exists(board):
    lines = open(board).read().splitlines()
    dates = [l for l in lines if l.startswith("## 20")]
    print("-- board last entries --")
    for l in dates[-3:]:
        print(l)
