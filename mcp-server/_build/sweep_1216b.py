import json, os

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

def body(r):
    h = r.get("body_sha256")
    if not h: return ""
    p = os.path.join(CH, "bodies", h)
    if os.path.exists(p):
        with open(p, errors="replace") as f:
            return f.read()
    return "<missing body file>"

inbox=load(f"{CH}/inbox.jsonl")
outbox=load(f"{CH}/outbox.jsonl")

for i,r in inbox:
    if r.get("_torn"): continue
    rid = r.get("request_id") or ""
    if "2026-12-16" in rid or "2026-12-16" in str(r.get("received_at") or ""):
        print("="*70)
        print("line",i,"|",r.get("message_id"),"|",rid,"| kind:",r.get("kind"),"| received:",r.get("received_at"))
        b = body(r)
        print("body:")
        print(b[:2200])
