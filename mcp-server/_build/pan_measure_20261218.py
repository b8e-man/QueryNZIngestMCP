#!/usr/bin/env python3
"""Measurement battery for the six open Panoptic issues (2026-12-18 filing).

Reads only: manifests, the docstore index, the fetch gate ledger, the gaps
ledgers, corpora.yaml and the scheduler job table. Prints one JSON facts file.
"""
import json
import os
import glob
import datetime as dt
import collections

EST = "/opt/data/querynz-estate"
SRC = os.path.join(EST, "sources")
DB = os.path.join(EST, "runtime", "db", "docs.sqlite")
GAPS = os.path.join(EST, "gaps")
LIVE = os.path.join(EST, "runtime", "live")
CORPORA = "/opt/data/qnz-mcp/corpora.yaml"
JOBS = os.path.join(EST, "runtime", "support", "scheduler", "jobs.toml")
NOW = dt.datetime.now(dt.timezone.utc)


def manifest_stats(src):
    p = os.path.join(SRC, src, "manifest.jsonl")
    rows = []
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    ids = {}
    withdrawn = 0
    for r in rows:
        sid = r.get("sha256") or r.get("id")
        ids[sid] = r
        if r.get("withdrawn"):
            withdrawn += 1
    live = {k: v for k, v in ids.items() if not v.get("withdrawn")}
    def newest(key):
        vals = [v.get(key) for v in live.values() if v.get(key)]
        return max(vals) if vals else None
    return {"manifest_rows": len(rows), "distinct_ids": len(ids),
            "withdrawn": withdrawn, "served": len(live),
            "newest_landed": newest("last_landed"),
            "newest_fetched": newest("fetched_at"),
            "oldest_fetched": min([v.get("fetched_at") for v in live.values() if v.get("fetched_at")], default=None)}


facts = {"generated_at": NOW.isoformat(timespec="seconds")}

# ── 1. fetch gate: effective held hosts ─────────────────────────────────────
held = {}
ledger = os.path.join(LIVE, "checks", "fetch-gate", "refusals.jsonl")
if os.path.exists(ledger):
    with open(ledger, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            held[r["host"]] = r
facts["fetchgate"] = {h: {"state": r["state"], "why": r["why"], "at": r["at"], "by": r.get("by")}
                      for h, r in held.items() if r.get("state") == "held"}
facts["fetchgate_recent_all"] = [r for r in sorted(held.values(), key=lambda x: x["at"])][-6:]

# ── 2. companies: what we hold ──────────────────────────────────────────────
comp = []
with open(CORPORA, encoding="utf-8") as f:
    for line in f:
        if "compan" in line.lower() or "nzbn" in line.lower() or "societ" in line.lower():
            comp.append(line.rstrip())
facts["companies_corpora_lines"] = comp
facts["companies_manifest"] = manifest_stats("companies_office_statistics")
with open(JOBS, encoding="utf-8") as f:
    jobs = f.read()
facts["companies_jobs"] = [ln.strip() for ln in jobs.splitlines()
                           if ("compan" in ln.lower() or "societ" in ln.lower() or "nzbn" in ln.lower()) and ln.strip().startswith("#") is False][:12]
facts["insolvency_jobs_present"] = "qv4-insolvency-capture" in jobs

# ── 3. councillor interests: the three councils ────────────────────────────
def ci_rows(pattern_hosts):
    p = os.path.join(SRC, "councillor_interests", "manifest.jsonl")
    out = collections.defaultdict(list)
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("withdrawn"):
                continue
            urls = [u.get("url", "") for u in (r.get("urls") or [])]
            u = urls[0] if urls else ""
            for h in pattern_hosts:
                if h in u:
                    out[h].append({"url": u, "fetched_at": r.get("fetched_at"),
                                   "bytes": r.get("size"), "kind": r.get("kind")})
    return out

ci = ci_rows(["dunedin.govt.nz", "gisborne.govt.nz", "kaipara.govt.nz"])
facts["councillor_interests"] = {
    h: {"rows": len(v), "newest": max([x["fetched_at"] for x in v if x["fetched_at"]], default=None),
        "sample": v[:12]}
    for h, v in ci.items()}
facts["councillor_interests_total"] = manifest_stats("councillor_interests")

# ── 4. courts families ─────────────────────────────────────────────────────
for src in ("courts", "courts-jdo", "courts-era", "courts-finder", "tenancy_tribunal",
            "real_estate_authority", "overseas-investment", "linz", "fma", "worksafe"):
    facts.setdefault("corpora", {})[src] = manifest_stats(src)

# ── 5. gaps ledgers: failed reads in the last 7 days ───────────────────────
cut = (NOW - dt.timedelta(days=7)).isoformat()
recent = []
for p in sorted(glob.glob(os.path.join(GAPS, "*.jsonl"))):
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            at = r.get("at") or ""
            if at >= cut:
                recent.append({"ledger": os.path.basename(p), "host": r.get("host"),
                               "url": (r.get("url") or "")[:110], "status": r.get("status"),
                               "reason": (r.get("reason") or "")[:90], "at": at})
facts["failed_reads_7d_count"] = len(recent)
facts["failed_reads_7d_by_ledger"] = dict(collections.Counter(r["ledger"] for r in recent))
facts["failed_reads_7d_by_host"] = dict(collections.Counter(r["host"] for r in recent))

print(json.dumps(facts, indent=1))
