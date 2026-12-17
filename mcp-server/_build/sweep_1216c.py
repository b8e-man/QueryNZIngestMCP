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

outbox=load(f"{CH}/outbox.jsonl")
targets=["in-56ab19cb9b892538","in-6686da69d8e1d3bd","in-f54012fefc9d396f","in-8e140e327c068528",
         "in-b820083aed08b9a5","in-4bf1b8ea67a54fb2","in-c0d97eccb44e3e66",
         "estate-panoptic-15ded9688742@2026-12-16","estate-panoptic-12ec31012eb2@2026-12-16",
         "estate-panoptic-ab4376fdcdc6@2026-12-16","estate-panoptic-b3db300ca21d@2026-12-16",
         "estate-listed-not-captured@2026-12-16","estate-listed-not-captured@2026-12-16b",
         "estate-hansard-index-host@2026-12-16"]
for i,o in outbox:
    a=o.get("amends") or ""
    if a in targets:
        print("line",i,"|",o.get("message_id"),"| amends:",a,"| sent:",o.get("sent_at") or o.get("received_at") or o.get("at"))
