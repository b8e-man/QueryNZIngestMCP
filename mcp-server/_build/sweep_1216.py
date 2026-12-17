import json

CH = "/opt/data/qnz-mcp/channel"
def load(p):
    rows=[]
    with open(p) as f:
        for i,line in enumerate(f,1):
            line=line.strip()
            if not line: continue
            try: rows.append((i,json.loads(line)))
            except Exception: rows.append((i,{"_torn":i}))
    return rows

inbox=load(f"{CH}/inbox.jsonl")
outbox=load(f"{CH}/outbox.jsonl")

amended=set()
for _,o in outbox:
    a=o.get("amends") or ""
    if a: amended.add(a)

for i,r in inbox:
    if r.get("_torn"): continue
    rid = r.get("request_id") or ""
    if "2026-12-16" in rid or "2026-12-16" in str(r.get("received_at") or ""):
        print("="*70)
        print("line",i,"|",r.get("message_id"),"|",rid,"| kind:",r.get("kind"),"| received:",r.get("received_at"),"| answered:", rid in amended or r.get("message_id") in amended)
        body=r.get("body") or r.get("summary") or r.get("text") or ""
        att=r.get("attachments")
        print("body:", str(body)[:1500].replace("\n"," | "))
        if att: print("attachments:", json.dumps(att)[:400])

print()
print("### outbox replies today:")
for i,o in outbox:
    ra=str(o.get("received_at") or o.get("sent_at") or "")
    if "2026-12-16" in ra:
        print("-",o.get("message_id"),"| amends:",o.get("amends"),"|",ra[:19])
