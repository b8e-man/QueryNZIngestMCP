"""S2/S7 local verdict matcher for estate-small-gaps@2026-11-30.
- S2: 79 citations -> held under an address (name it) / not held
- S7: 60 addresses -> held under another address (by hash) / held at the
  address / not held
Reads only local manifests + the ask bodies. Writes small-gaps-match-20261201.json.
"""
import json, glob, re, os, collections

BODY_30 = "/opt/data/qnz-mcp/channel/bodies/18076eb799b73022fbd3362b36f595c7e04e6ceadb63789ea3b6012b351b71f5"
BODY_30B = "/opt/data/qnz-mcp/channel/bodies/22d9efdca5416041f200f378b68ea2f10cb9cb2145f5384fd9d21936f623f77e"

b30 = json.load(open(BODY_30))
b30b = json.load(open(BODY_30B))
s2 = next(s for s in b30["sections"] if s["section"] == "courts-judgments")
s7 = next(s for s in b30b["sections"] if s["section"] == "court-and-era-addresses")

# expand S7 addresses into a flat list of (key, address)
s7_addrs = []
for host_key, items in s7["addresses"].items():
    if host_key.startswith("courtsofnz"):
        base = "https://www.courtsofnz.govt.nz/assets/cases/"
        for it in items:
            s7_addrs.append(("courtsofnz", base + it))
    elif host_key.startswith("determinations"):
        for n in items:
            s7_addrs.append(("era", f"https://determinations.era.govt.nz/assets/elawpdf/2026/2026-nzera-{n}.pdf"))
    else:
        for it in items:
            s7_addrs.append(("envc", it))  # citation only
print("S2 citations:", sum(len(v) for v in s2["citations"].values()), " S7 addrs:", len(s7_addrs))

# ── index every manifest ─────────────────────────────────────────────────────
MANIFESTS = (glob.glob("/opt/data/querynz-estate/sources/*/manifest.jsonl")
             + glob.glob("/opt/data/news-scrapers/data/*/manifest.jsonl")
             + glob.glob("/opt/data/news-scrapers/data-*/*/manifest.jsonl")
             + ["/opt/data/court-scraper/records.jsonl",
                "/opt/data/court-scraper/data/mlc_data_records.jsonl"])

seg_to = collections.defaultdict(list)   # last path segment -> [(source, address)]
sha_to = collections.defaultdict(list)   # sha -> [(source, address)]
name_to = collections.defaultdict(list)  # full url/name -> [(source, address)]
addr_sha = collections.defaultdict(set)  # norm address -> {sha}

def norm_addr(u):
    u = u.split("?")[0].split("#")[0]
    return u.rstrip("/").lower()

for mf in MANIFESTS:
    source = mf
    with open(mf) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            addrs = []
            for key in ("url", "source_url", "name"):
                v = r.get(key)
                if isinstance(v, str) and "://" in v:
                    addrs.append(v)
            for u in (r.get("urls") or []):
                if isinstance(u, dict) and u.get("url"):
                    addrs.append(u["url"])
            for n in (r.get("names") or []):
                if isinstance(n, str) and "://" in n:
                    addrs.append(n)
            for hkey in ("sha256", "content_sha256"):
                h = r.get(hkey)
                if h:
                    sha_to[h].append((source, addrs[0] if addrs else ""))
            for a in addrs:
                seg = norm_addr(a).rsplit("/", 1)[-1]
                seg_to[seg].append((source, a))
                name_to[norm_addr(a)].append((source, a))
                for hkey in ("sha256", "content_sha256"):
                    if r.get(hkey):
                        addr_sha[norm_addr(a)].add(r[hkey])
print("indexed segs:", len(seg_to), "shas:", len(sha_to))

# ── S2 verdicts ──────────────────────────────────────────────────────────────
def cit_tokens(court, year, num):
    n = int(num)
    toks = set()
    for sep in ("-", "_"):
        toks.add(f"{year}{sep}{court.lower()}{sep}{n}".lower())
        toks.add(f"{year}{sep}{court.lower()}{sep}{n}.pdf".lower())
    toks.add(f"{year} {court} {n}".lower())
    toks.add(f"[{year}] {court} {n}".lower())
    return toks

s2_verdict = {}
for court, nums in s2["citations"].items():
    year, cname = court.split()  # e.g. "2025 NZCA"
    for n in nums:
        key = f"[{year}] {cname} {n}"
        hits = []
        for tok in cit_tokens(cname, year, n):
            if tok in seg_to:
                hits += seg_to[tok]
        # wider: segment contains the token-ish pattern
        if not hits:
            pat = re.compile(rf"{year}[-_]{cname.lower()}[-_]{n}(\.pdf)?$", re.I)
            for seg, lst in seg_to.items():
                if pat.match(seg):
                    hits += lst
        uniq = []
        seen = set()
        for src, a in hits:
            k = (src, norm_addr(a))
            if k not in seen:
                seen.add(k)
                uniq.append({"source": src, "address": a})
        s2_verdict[key] = uniq[:4] if uniq else []
print("S2 held-under-address:", sum(1 for v in s2_verdict.values() if v), "/", len(s2_verdict))

# ── S7 verdicts ──────────────────────────────────────────────────────────────
s7_verdict = {}
for kind, a in s7_addrs:
    key = a if kind != "envc" else a
    entry = {"kind": kind, "at_address": [], "held_elsewhere": []}
    na = norm_addr(a)
    if kind != "envc":
        seg = na.rsplit("/", 1)[-1]
        entry["at_address"] = [{"source": s, "address": ad} for s, ad in seg_to.get(seg, [])[:4]]
        # hash cross-match via the prebuilt index
        shas = addr_sha.get(na, set())
        for h in shas:
            for s, ad in sha_to[h]:
                if norm_addr(ad) != na and ad:
                    entry["held_elsewhere"].append({"source": s, "address": ad, "sha256": h})
        # dedupe
        seen = set()
        ded = []
        for e in entry["held_elsewhere"]:
            k = (e["source"], norm_addr(e["address"]))
            if k not in seen:
                seen.add(k)
                ded.append(e)
        entry["held_elsewhere"] = ded[:4]
    else:
        # citation only: search names/urls/segments for the citation token
        m = re.match(r"(\d{4}) (\w+) (\d+)", a)
        if m:
            y, c, n = m.groups()
            pat = re.compile(rf"{y}[-_ ]?{c.lower()}[-_ ]?{n}(\.pdf)?$", re.I)
            for seg, lst in seg_to.items():
                if pat.match(seg) or f"{y} {c} {n}".lower() in seg.lower():
                    entry["at_address"] += [{"source": s, "address": ad} for s, ad in lst[:2]]
    s7_verdict[key] = entry

sumry = collections.Counter()
for k, v in s7_verdict.items():
    if v["held_elsewhere"]:
        sumry["held_elsewhere"] += 1
    elif v["at_address"]:
        sumry["at_address"] += 1
    else:
        sumry["not_held"] += 1
print("S7 verdicts:", dict(sumry))

json.dump({"s2": s2_verdict, "s7": s7_verdict},
          open("/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-match-20261201.json", "w"), indent=1)
print("MATCH DONE")
