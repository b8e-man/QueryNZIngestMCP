import json, os

CH = "/opt/data/qnz-mcp/channel"
BOARD = "/opt/data/querynz-estate/asks-board.md"

def load_jsonl(p):
    rows = []
    with open(p) as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line: continue
            try:
                rows.append(json.loads(line))
            except Exception:
                rows.append({"_torn_line": i})
    return rows

inbox = load_jsonl(os.path.join(CH, "inbox.jsonl"))
outbox = load_jsonl(os.path.join(CH, "outbox.jsonl"))

amended = set()
for o in outbox:
    for k in ("amends", "request", "request_id", "re"):
        v = o.get(k)
        if v: amended.add(v)

def body(sha):
    p = os.path.join(CH, "bodies", sha)
    if not os.path.exists(p): return None
    with open(p) as f:
        raw = f.read().strip()
    try:
        return json.loads(raw)
    except Exception:
        return {"_unparsed_head": raw[:200]}

# untriaged: latest inbox entry per request with no out- reply amending it
seen = {}
for i, r in enumerate(inbox):
    if "_torn_line" in r: continue
    seen[r.get("request_id")] = (i, r)

untriaged = []
for req, (i, r) in seen.items():
    if req in amended: continue
    # also check any outbox row amending a substring
    if any(req in str(o.get("amends", "")) for o in outbox): continue
    untriaged.append((i, r))

print("=== untriaged (no reply amends them):", len(untriaged))
for i, r in untriaged[-10:]:
    b = body(r.get("body_sha256", ""))
    print("---")
    print("line", i+1, "| request:", r.get("request_id"), "| kind:", r.get("kind"), "| received:", r.get("received_at"))
    if b:
        if "_unparsed_head" in b:
            print("  body unparsed:", b["_unparsed_head"][:180])
        else:
            for k in ("what_this_is", "summary", "ask", "missing", "ruling", "note", "sections"):
                if k in b:
                    print(f"  {k}:", str(b[k])[:280].replace("\n", " "))
    else:
        print("  body MISSING on disk for sha", r.get("body_sha256", "")[:16])

print()
print("=== board mirror tail:")
with open(BOARD) as f:
    lines = f.read().splitlines()
headings = [l for l in lines if l.startswith("## ")]
print("last 6 entries:", *["  " + h for h in headings[-6:]], sep="\n")
