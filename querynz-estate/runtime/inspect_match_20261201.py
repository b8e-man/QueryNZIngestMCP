import json

m = json.load(open("/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-match-20261201.json"))

s2 = m["s2"]
missing = [k for k, v in s2.items() if not v]
print("S2 not held:", missing)
held = [(k, v) for k, v in s2.items() if v]
print("S2 sample held:")
for k, v in held[:6]:
    print(" ", k, "->", [(h["source"].split("/")[-2], h["address"][:80]) for h in v])
# which sources hold the S2 matches
import collections
srcs = collections.Counter()
for k, v in s2.items():
    for h in v:
        srcs[h["source"]] += 1
print("S2 hit sources:", dict(srcs))

s7 = m["s7"]
print("\nS7 sample entries:")
for i, (k, v) in enumerate(s7.items()):
    if i < 4 or v["at_address"] or v["held_elsewhere"]:
        print(" ", k[:90], "| at:", v["at_address"][:1], "| else:", v["held_elsewhere"][:1])
print("S7 keys total:", len(s7))
