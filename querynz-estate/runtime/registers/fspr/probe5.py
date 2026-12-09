#!/usr/bin/env python3
"""Probe: why does the Financial Services tabSelect return the General panel?
Prints the detail page's tab-strip onclicks verbatim + the tabSelect response
markers for one provider. Reads only; writes nothing to the manifest."""
import re, sys
sys.path.insert(0, "/opt/data/querynz-estate/runtime/registers/fspr")
import capture

lane = capture.Lane(0.5)
inst = capture.Instance(lane)
frag = inst.search("FSP1000381", "Equals")
m = capture.ROW_RE.search(frag)
st, hdrs, body, final_url = inst.detail_nav(m.group("cb"))
dfrag = body.decode("utf-8", "replace")
print("detail bytes:", len(dfrag), "| has 'View FSP Details':",
      ("View FSP Details" in dfrag))

print("--- tab anchors (onclick verbatim) ---")
for chunk in dfrag.split("<a ")[1:]:
    head = chunk[:2500]
    if 'id="taba' in head:
        line = re.search(r'id="taba[^>]*', head)
        print(repr((line.group(0) if line else head[:300])[:400]))

svc, meta = capture.fetch_services(lane, final_url, dfrag)
print("--- fetch_services ->", meta)
if svc:
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", svc))
    low = txt.lower()
    print("bytes:", len(svc))
    for marker in ("view fsp details", "financial services", "general details",
                   "no financial services", "discretionary", "providing"):
        print("  marker %r -> %d hits" % (marker, low.count(marker)))
    i = low.rfind("financial services")
    print("  text after LAST 'financial services':", txt[i:i + 300])
    print("  head:", txt[:300])
