#!/usr/bin/env python3
"""Query NZ Ingest MCP — the contents of the corpora, nothing else.

Design rules:
- The server reports WHAT the database holds: records, counts, date ranges,
  freshness, statistics — and per-record capture provenance (as-received
  hash, fetch time, HTTP status). Model-made fields carry an `annotation`
  block naming them and their generator; `updated_at` moves when a record
  is re-processed.
- Consumers are expected to ingest the ENTIRE corpus through this interface.
  `records` paginates in stable arrival order with a resumable cursor — the
  bulk-ingestion path.
- Fresh records land at the end of that order. `corpora()` reports counts and
  recent-arrival counts, so a consumer always knows when there is new data
  to pull; `records(cursor=...)` delivers it.
- Statistics are measurements with error bars (n_docs, low_n flags), never
  conclusions.

Transport: MCP Streamable HTTP on 0.0.0.0:8646/mcp (see corpora.yaml).
Metering: every tool call is appended to metering.jsonl (per-call).
"""

import bisect
import base64
import hashlib
import glob
import json
import math
import os
import re
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

import yaml
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ResourceNotFoundError
from mcp.types import (BlobResourceContents, EmbeddedResource, TextContent,
                       TextResourceContents)

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(BASE, "corpora.yaml")
METER_F = os.path.join(BASE, "metering.jsonl")
MINTED_F = os.path.join(BASE, "minted_corpora.jsonl")
# Lane facts for the asks_status daily health line (estate-decay@2026-12-07,
# prevention (c)): the cron store + per-run outputs + lane file mtimes —
# read LIVE on every call, never from a cached/stale ledger.
CRON_JOBS_F = "/opt/data/cron/jobs.json"
CRON_OUT_D = "/opt/data/cron/output"
from index import (Corpus, TEXT_FIELD_KEYS, now_iso, norm_date)
def meter(tool: str, params: dict, n_results: int, ms: float) -> None:
    rec = {
        "ts": now_iso(),
        "tool": tool,
        "params_sha": hashlib.sha256(
            json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()[:16],
        "n_results": n_results,
        "ms": round(ms, 1),
    }
    try:
        with open(METER_F, "a") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass
CFG = yaml.safe_load(open(CONFIG))
MEASURE_CFG = CFG.get("measure", {})
CORPORA = {}
for _n, _c in CFG["corpora"].items():
    CORPORA[_n] = Corpus(_n, _c)
    import gc
    gc.collect()          # big corpora: free parse transients before the next

mcp = MCPServer(
    name="query-nz-ingest",
    version="0.2.0",
    instructions=("The contents of NZ government-publication corpora: records, "
                  "counts, date ranges, freshness and statistics. Consumers may "
                  "ingest the full corpus through the `records` tool (stable arrival "
                  "order; resumable either by position `cursor` or by stable "
                  "`after_seq`, which no withdrawal can move — `corpora()` reports "
                  "each corpus's `max_seq`, and completion is "
                  "`next_after_seq == max_seq`). Each record "
                  "carries capture provenance (as-received hash, fetch time, HTTP "
                  "status); model-made fields are named in an `annotation` block; "
                  "`updated_at` moves when a record changes; `changes()` reports "
                  "withdrawals with withdrawn_at + withdrawn_reason."))


def _fresh(name: str) -> Corpus:
    CORPORA[name].reload()
    return CORPORA[name]


def _family(rec: dict) -> str:
    """pdf | html | raw — declared content_type wins; file extension fills
    the gap for stores that carry no content_type (e.g. mlc bulk data)."""
    ctype = str(rec["fields"].get("content_type") or "").split(";")[0].strip()
    path = str(rec.get("file") or "").lower()
    if ctype == "application/pdf" or (not ctype and path.endswith(".pdf")):
        return "pdf"
    if ctype.startswith("text/html") or (not ctype and path.endswith((".html", ".htm"))):
        return "html"
    return "raw"


def _file_uri(corpus: str, r: dict):
    """Where this record's captured bytes live — a URI that resolves via
    resources/read (qnz-pdf/html/raw by content type)."""
    if not r.get("file"):
        return None
    return f"qnz-{_family(r)}://{corpus}/{r['seq']}"


def _strip_text_deep(v):
    """include_text=false at any depth: drop named text fields and any
    string beyond the length threshold, recursively (rule 2026-11-09:
    comment bodies live INSIDE comments[] dicts — a top-level-only filter
    still ships them)."""
    if isinstance(v, str):
        return None if len(v) > 300 else v
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            if k in TEXT_FIELD_KEYS:
                continue
            y = _strip_text_deep(x)
            if y is not None:
                out[k] = y
        return out
    if isinstance(v, list):
        out = []
        for x in v:
            y = _strip_text_deep(x)
            if y is not None:
                out.append(y)
        return out
    return v


def _rec_out(r: dict, include_text: bool = True,
             corpus: str | None = None) -> dict:
    out = {"seq": r["seq"], "id": r["id"], **r["fields"]}
    if corpus:
        out["file_uri"] = _file_uri(corpus, r)
        for alias, src_f in (CORPORA[corpus].cfg.get("aliases") or {}).items():
            if out.get(alias) in (None, "") and out.get(src_f) not in (None, ""):
                out[alias] = out[src_f]
    if r["date"] and not out.get("date"):
        out["date"] = r["date"]
    if r.get("updated_at"):
        out["updated_at"] = r["updated_at"]
    if r.get("capture"):
        out["capture"] = r["capture"]
    if r.get("file"):
        out["file"] = r["file"]
    if r.get("annotation"):
        out["annotation"] = r["annotation"]
    if include_text:
        out["text"] = r["fields"].get("text") or r["text"]
        return out
    # metadata-only pass: the database's texts stay behind — top level
    # AND inside list/dict fields (comments[] bodies, nested html)
    for k in list(out):
        v = out[k]
        if k in TEXT_FIELD_KEYS or (isinstance(v, str) and len(v) > 300):
            del out[k]
        elif isinstance(v, (dict, list)):
            out[k] = _strip_text_deep(v)
    return out


def _parse_ymd(s: str) -> str:
    return norm_date(s)


@mcp.tool()
def corpora() -> dict:
    """READ (inventory). What the database holds, per corpus: record count,
    date range, the ingestion cursor (= record count; records are appended in
    stable arrival order), and freshness — how many records landed in the last
    24 hours and when the newest arrived. `max_seq` is the highest seq ever
    issued for the corpus (withdrawn records included) beside the live count;
    resume the bulk feed from it with `records(after_seq=...)` — completion is
    `next_after_seq == max_seq`. `ingest_cursor` is the count of records
    currently served and can decrease after a withdrawal. Read this first;
    poll it to detect fresh records, then pull them with `records`."""
    t0 = time.time()
    out = []
    for name in CFG["corpora"]:
        c = _fresh(name)
        item = {"name": name,
                "label": c.cfg.get("label"),
                "source_category": c.cfg.get("source_category"),
                "has_files": bool(c.cfg.get("path_root"))}
        item.update(c.freshness())
        sch = dict(c.schema())
        sch["aliases"] = dict(c.cfg.get("aliases") or {})
        item["schema"] = sch
        out.append(item)
    meter("corpora", {}, len(out), (time.time() - t0) * 1000)
    return {"corpora": out,
            "note": "Counts and freshness only. Pull records with `records`."}


@mcp.tool()
def records(corpus: str, cursor: int = 0, limit: int = 50,
            include_text: bool = True, doc_type: str | None = None,
            after_seq: int | None = None) -> dict:
    """READ (bulk ingestion). The corpus in stable arrival order, paginated.
    `cursor` is the number of records already ingested (0 = start); each
    response returns the next batch and `next_cursor`. When `next_cursor`
    equals `ingest_cursor` from `corpora()`, the consumer has everything —
    poll `corpora()` for fresh arrivals, then call again with the saved
    cursor to pull only what landed since. Record fields are the database's
    own; each carries capture provenance and, where fields are model-made,
    an annotation block. Set include_text=false for a metadata-only pass.
    `doc_type` filters to one document type (e.g. judgment_pdf,
    media_release) on corpora that declare a doc_type_field; the cursor
    then counts positions within the filtered set.
    `after_seq` is the withdrawal-proof resume (preferred for bulk pulls):
    pass the last seq you took and you get records with seq greater than it,
    in seq order, with `next_after_seq` to pass next and `max_seq` (highest
    seq ever issued, withdrawn records included) from `corpora()`. seq is
    stable and never reused, so a withdrawal cannot move the resume point —
    while `cursor` counts positions over the records still served and those
    positions compact after a withdrawal. Start with after_seq=-1; your
    completion check is `next_after_seq == max_seq`. The legacy `cursor`
    parameters keep working unchanged."""
    t0 = time.time()
    if corpus not in CORPORA:
        return {"error": f"unknown corpus {corpus!r}", "available": list(CORPORA)}
    c = _fresh(corpus)
    cursor = max(0, int(cursor))
    lim = max(1, min(int(limit), 200))
    sel = c.records
    if doc_type:
        dtf = c.cfg.get("doc_type_field")
        if not dtf:
            return {"error": f"corpus {corpus!r} declares no doc_type_field",
                    "corpus": corpus}
        sel = [r for r in c.records if r["fields"].get(dtf) == doc_type]
    if after_seq is not None:
        after_seq = int(after_seq)
        batch, start, next_after, max_seq = c.seq_page(after_seq, lim, sel)
        out = [_rec_out(r, include_text, corpus) for r in batch]
        meter("records", {"corpus": corpus, "after_seq": after_seq,
                          "doc_type": doc_type},
              len(out), (time.time() - t0) * 1000)
        return {"corpus": corpus, "total": len(sel), "doc_type": doc_type,
                "after_seq": after_seq, "next_after_seq": next_after,
                "max_seq": max_seq, "cursor": start,
                "next_cursor": start + len(out),
                "schema_hash": c.schema()["schema_hash"],
                "records": out}
    batch = sel[cursor:cursor + lim]
    out = [_rec_out(r, include_text, corpus) for r in batch]
    meter("records", {"corpus": corpus, "cursor": cursor, "doc_type": doc_type},
          len(out), (time.time() - t0) * 1000)
    return {"corpus": corpus, "total": len(sel), "doc_type": doc_type,
            "cursor": cursor, "next_cursor": cursor + len(out),
            "schema_hash": c.schema()["schema_hash"],
            "records": out}


@mcp.tool()
def changes(corpus: str, since: str, cursor: int = 0, limit: int = 100,
            include_text: bool = True) -> dict:
    """READ (change feed). Everything that moved after `since` — fresh
    arrivals AND records whose `updated_at` moved (re-processing) — in
    (updated_at, seq) order, paginated like `records`. `since` is an ISO
    stamp taken from a previous response's updated_at. Page with
    `next_cursor` until empty, then poll again with the newest updated_at
    seen as the next `since`. Withdrawals appear in `events` carrying
    `withdrawn_at` + `withdrawn_reason`, so a client can tell a deleted
    record (a permanent seq hole, never renumbered) from one never served —
    poll with the newest stamp seen from either records' `updated_at` or
    events' stamps."""
    t0 = time.time()
    if corpus not in CORPORA:
        return {"error": f"unknown corpus {corpus!r}", "available": list(CORPORA)}
    c = _fresh(corpus)
    lim = max(1, min(int(limit), 200))
    cursor = max(0, int(cursor))
    sel = sorted((r for r in c.records if r["updated_at"] > since),
                 key=lambda r: (r["updated_at"], r["seq"]))
    page = sel[cursor:cursor + lim]
    out = [_rec_out(r, include_text, corpus) for r in page]
    # Lifecycle events from the re-verify pass (removals/suppressions,
    # content churn, restorations) — a removal is a first-class event,
    # not silence. Source: change_events.jsonl beside the record file
    # (see court-scraper/reverify_courts.py). Kept in their own key so
    # record parsers are unaffected.
    events = []
    ev_path = os.path.join(os.path.dirname(c.cfg.get("record_file", "")),
                           "change_events.jsonl")
    if os.path.exists(ev_path):
        try:
            with open(ev_path) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if e.get("detected_at", "") > since:
                        events.append(e)
        except OSError:
            pass
    # withdrawals (the retention cull's ledger): one event per withdrawn id,
    # keyed withdrawn_at + withdrawn_reason — merged into the same stream so
    # one `since` cursor covers both.
    events.extend(c.withdrawals(since))
    events.sort(key=lambda e: str(e.get("withdrawn_at")
                                  or e.get("detected_at") or ""))
    events = events[cursor:cursor + lim]
    meter("changes", {"corpus": corpus}, len(out), (time.time() - t0) * 1000)
    return {"corpus": corpus, "since": since, "total": len(sel),
            "cursor": cursor, "next_cursor": cursor + len(out),
            "schema_hash": c.schema()["schema_hash"],
            "records": out, "events": events}


@mcp.tool()
def search(query: str, corpus: str | None = None, date_from: str | None = None,
           date_to: str | None = None, limit: int = 20, offset: int = 0,
           doc_type: str | None = None) -> dict:
    """READ (find). Case-insensitive AND search over record text across one
    corpus or all. Empty query browses (use the date filters). Returns
    matching records with a text snippet — summaries of the data, not of
    anything else. `doc_type` restricts to one document type (e.g.
    judgment_pdf, media_release); corpora without a doc_type_field are
    skipped when it is set."""
    t0 = time.time()
    terms = [t.lower() for t in query.split() if t.strip()]
    if corpus is not None and corpus not in CORPORA and not corpus.startswith("mint:"):
        return {"error": f"unknown corpus {corpus!r}", "available": list(CORPORA)}
    if corpus is not None and corpus.startswith("mint:"):
        res = _search_mint(corpus[5:], terms, date_from, date_to, limit, offset, t0)
        return res
    hits = []
    rxs = [re.compile(re.escape(t), re.I) for t in terms]
    names = [corpus] if corpus else list(CORPORA)
    for name in names:
        c = _fresh(name)
        dtf = c.cfg.get("doc_type_field") if doc_type else None
        for rec in c.records:
            if doc_type and (not dtf or rec["fields"].get(dtf) != doc_type):
                continue
            d = rec["date"]
            if date_from and d and d < _parse_ymd(date_from):
                continue
            if date_to and d and d > _parse_ymd(date_to):
                continue
            if not all(rx.search(rec["text"]) for rx in rxs):
                continue
            hits.append({"corpus": name, "seq": rec["seq"], "id": rec["id"],
                         "date": d or None, "title": rec["title"] or None,
                         "snippet": _snippet(rec["text"], terms[0]) if terms else None})
    total = len(hits)
    page = hits[offset:offset + max(1, min(limit, 100))]
    meter("search", {"q": query, "corpus": corpus}, total, (time.time() - t0) * 1000)
    return {"hits": page, "total": total, "offset": offset, "limit": limit}


def _snippet(text: str, term: str, width: int = 140) -> str:
    i = text.lower().find(term)
    if i < 0:
        return text[:width]
    a = max(0, i - width // 2)
    return text[a:a + width]


def _search_mint(name, terms, date_from, date_to, limit, offset, t0):
    mint = _load_minted(name)
    if not mint:
        return {"error": f"no minted subset named {name!r}", "minted_subsets": _load_minted()}
    ids = set(mint.get("included_ids", []))
    hits = []
    rxs = [re.compile(re.escape(t), re.I) for t in terms]
    for cname, idsel in mint.get("corpus_ids", {}).items():
        c = _fresh(cname)
        sel = set(idsel)
        for rec in c.records:
            if rec["id"] not in sel or rec["id"] not in ids:
                continue
            d = rec["date"]
            if date_from and d and d < _parse_ymd(date_from):
                continue
            if date_to and d and d > _parse_ymd(date_to):
                continue
            if not all(rx.search(rec["text"]) for rx in rxs):
                continue
            hits.append({"corpus": cname, "seq": rec["seq"], "id": rec["id"],
                         "date": d or None, "title": rec["title"] or None,
                         "snippet": _snippet(rec["text"], terms[0]) if terms else None,
                         "subset": name})
    total = len(hits)
    page = hits[offset:offset + max(1, min(limit, 100))]
    meter("search", {"mint": name}, total, (time.time() - t0) * 1000)
    return {"hits": page, "total": total, "offset": offset, "limit": limit,
            "subset_definition": {k: mint[k] for k in ("name", "threshold",
                                                       "measure_kind", "keywords",
                                                       "created_at") if k in mint}}


@mcp.tool()
def get(record_id: str, corpus: str | None = None) -> dict:
    """READ (detail). One record in full — the database's own fields and text,
    nothing else."""
    t0 = time.time()
    if corpus is not None and corpus not in CORPORA:
        return {"error": f"unknown corpus {corpus!r}", "available": list(CORPORA)}
    names = [corpus] if corpus else list(CORPORA)
    for name in names:
        c = _fresh(name)
        for rec in c.records:
            if rec["id"] == record_id:
                meter("get", {"id": record_id, "corpus": corpus}, 1,
                      (time.time() - t0) * 1000)
                return {"corpus": name,
                        **_rec_out(rec, include_text=True, corpus=name)}
    meter("get", {"id": record_id, "corpus": corpus}, 0, (time.time() - t0) * 1000)
    return {"error": "not found", "record_id": record_id}


@mcp.tool()
def measure(keywords: list[str], corpora_filter: list[str] | None = None,
            measure_kind: str = "count", date_from: str | None = None,
            date_to: str | None = None,
            mint_name: str | None = None, mint_threshold: float | None = None) -> dict:
    """REDUCER (statistics), optionally ROUTER (named subset).
    Keyword x corpus matrix with three separable measures:
    count (raw), rate (per 10k words), salience (weighted log-odds with
    informative Dirichlet prior, z-scored). Every cell carries n_docs and a
    low_n flag — small corpora are annotated, never hidden. With mint_name +
    mint_threshold, records at/above the threshold (on count or rate) are
    gathered into a named subset, searchable as corpus='mint:<name>'; every
    exclusion is recorded with its value and the threshold it failed."""
    t0 = time.time()
    if not keywords:
        return {"error": "no keywords"}
    if measure_kind not in ("count", "rate", "salience"):
        return {"error": "measure_kind must be count|rate|salience"}
    kws = [k.lower() for k in keywords]
    kws_rx = [re.compile(re.escape(k), re.I) for k in kws]
    names = ([n for n in corpora_filter if n in CORPORA]
             if corpora_filter else list(CORPORA))
    stats = {}
    per_doc = {}
    global_counts = {k: 0 for k in kws}
    global_words = 0
    for name in names:
        c = _fresh(name)
        dmap = {k: 0 for k in kws}
        docs = {}
        words = 0
        n_docs = 0
        for rec in c.records:
            d = rec["date"]
            if date_from and d and d < _parse_ymd(date_from):
                continue
            if date_to and d and d > _parse_ymd(date_to):
                continue
            w = rec.get("_words")
            if w is None:
                w = len(rec["text"].split())
                rec["_words"] = w
            hits = {}
            for rx, k in zip(kws_rx, kws):
                n = sum(1 for _ in rx.finditer(rec["text"]))
                if n:
                    dmap[k] += n
                    hits[k] = n
            if hits:
                docs[rec["id"]] = {"hits": hits, "words": w}
            words += w
            n_docs += 1
        stats[name] = {"counts": dmap, "words": words, "n_docs": n_docs}
        per_doc[name] = docs
        for k in kws:
            global_counts[k] += dmap[k]
        global_words += words

    cells = []
    rate_per = float(MEASURE_CFG.get("rate_per", 10000))
    prior = float(MEASURE_CFG.get("prior_strength", 200.0))
    low_n = int(MEASURE_CFG.get("low_n_docs", 5))
    weights = MEASURE_CFG.get("source_weights") or {}
    for name in names:
        st = stats[name]
        for k in kws:
            y = st["counts"][k]
            n = max(st["words"], 1)
            cell = {
                "keyword": k,
                "corpus": name,
                "count": y,
                "corpus_words": st["words"],
                "n_docs": st["n_docs"],
                "rate_per_10k": round(y / n * rate_per, 3),
                "low_n": st["n_docs"] < low_n,
            }
            if measure_kind == "salience":
                y_rest = global_counts[k] - y
                n_rest = max(global_words - st["words"], 1)
                aw = prior * ((global_counts[k] + 0.5) / (global_words + 1.0))
                lo = (math.log((y + aw) / (n + prior - y - aw))
                      - math.log((y_rest + aw) / (n_rest + prior - y_rest - aw)))
                var = 1.0 / (y + aw) + 1.0 / (y_rest + aw)
                cell["salience"] = round(lo, 4)
                cell["z"] = round(lo / math.sqrt(var), 3)
            w = weights.get(name)
            if w:
                cell["judgement_weight"] = w
                cell["weighted_" + measure_kind] = round(
                    cell.get({"count": "count", "rate": "rate_per_10k",
                              "salience": "salience"}[measure_kind], 0) * float(w), 4)
            cells.append(cell)

    out = {"cells": cells, "measure_kind": measure_kind,
           "prior_strength": prior if measure_kind == "salience" else None,
           "rate_per": rate_per,
           "note": ("Cells carry n_docs and low_n flags. Salience = weighted "
                    "log-odds vs the rest of the selected corpora.")}
    if mint_name is not None and mint_threshold is not None:
        if measure_kind == "salience":
            out["mint"] = {"error": "salience is corpus-level; mint on count or rate"}
        else:
            out["mint"] = _mint(mint_name, kws, measure_kind, float(mint_threshold),
                                per_doc, stats, names)
    meter("measure", {"keywords": kws, "kind": measure_kind, "corpora": names},
          len(cells), (time.time() - t0) * 1000)
    return out


def _mint(name, kws, measure_kind, threshold, per_doc, stats, names):
    """Router: mint a named subset. Records EVERY disposition (included vs
    excluded with the record's value and the threshold) — thresholds never
    drop records silently."""
    rate_per = float(MEASURE_CFG.get("rate_per", 10000))
    included, excluded = [], []
    corpus_ids = {}
    for cname in names:
        st = stats[cname]
        sel = []
        for rid, entry in per_doc[cname].items():
            value = sum(entry["hits"].values())
            if measure_kind == "rate":
                value = value / max(entry["words"], 1) * rate_per
            if value >= threshold:
                included.append(rid)
                sel.append(rid)
            else:
                excluded.append({"record_id": rid, "value": round(float(value), 3),
                                 "reason": f"value {value:.3f} < threshold {threshold}"})
        corpus_ids[cname] = sel
    mint_rec = {
        "name": name,
        "created_at": now_iso(),
        "keywords": kws,
        "measure_kind": measure_kind,
        "threshold": threshold,
        "included_ids": included,
        "corpus_ids": corpus_ids,
        "excluded": excluded[:2000],
        "excluded_total": len(excluded),
        "excluded_recorded": min(len(excluded), 2000),
    }
    with open(MINTED_F, "a") as f:
        f.write(json.dumps(mint_rec, ensure_ascii=False) + "\n")
    return {"name": name, "included": len(included), "excluded": len(excluded),
            "excluded_audit_truncated": len(excluded) > 2000,
            "searchable_as": f"mint:{name}"}


def _load_minted(name: str | None = None):
    if not os.path.exists(MINTED_F):
        return [] if name is None else None
    out = []
    with open(MINTED_F, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if name is not None:
                if r.get("name") == name:
                    return r
            else:
                out.append({"name": r.get("name"), "created_at": r.get("created_at"),
                            "keywords": r.get("keywords"),
                            "measure_kind": r.get("measure_kind"),
                            "threshold": r.get("threshold"),
                            "included": len(r.get("included_ids", [])),
                            "excluded_total": r.get("excluded_total")})
    return out if name is None else None


# -- gaps: completeness measurement (courts corpus vs the NZLII index) -----
GAPS_CFG = CFG.get("gaps", {})
GAP_CITE_RE = re.compile(r"(19|20)(\d{2})[-_]?(NZ[A-Za-z]{2,8})[-_](\d{1,4})(?!\d)")
#: the queue's case-name shape ("R v LUKA [2026] NZHC 1938") — spaced, bracketed
#: (measured 2026-12-03: the hyphen regex above missed every JDO-enumerated
#: decision, inflating "missing" by 20,302)
GAP_CITE_LOOSE = re.compile(r"\[(19|20)(\d{2})\]\s+(NZ[A-Za-z]{2,8})\s+(\d{1,4})(?!\d)")


def _gap_key(series, year, num):
    """Canonical (SERIES, year, num) triple — uppercased series, unpadded
    num (NZLII's index carries '043' and '43' as duplicate URL variants)."""
    return (series.upper(), int(year), str(int(num)))


def _gap_ids_from_files(files):
    ids = set()
    for path in files:
        if not path or not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                for field in ("url", "path", "case_name", "case_slug"):
                    s = urllib.parse.unquote(str(row.get(field) or ""))
                    for m in GAP_CITE_RE.finditer(s):
                        ids.add(_gap_key(m.group(3), m.group(1) + m.group(2),
                                         m.group(4)))
                    for m in GAP_CITE_LOOSE.finditer(s):
                        ids.add(_gap_key(m.group(3), m.group(1) + m.group(2),
                                         m.group(4)))
    return ids


@mcp.tool()
def gaps(series: str | None = None, sample: int = 15) -> dict:
    """MEASUREMENT (completeness, courts corpus). Per-series gap analysis
    against the NZLII comparison index — NZLII is used as a COMPARISON
    source only (case IDs as metadata, never content). For each series:
    ids in the comparison index, ids in our own corpus index (filenames/
    URLs/case names), the difference, and how much of the difference has
    been PROBED against the official source (not_on_courtsofnz = verified
    absent from the open official site — the JDO back-catalogue evidence).
    Pass `series` (e.g. 'NZHC') for one series. Numbers are measurements
    with their methodology and caveats attached, not conclusions."""
    t0 = time.time()
    nzlii = set()
    nz_path = GAPS_CFG.get("nzlii_ids_file")
    if nz_path and os.path.exists(nz_path):
        with open(nz_path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    nzlii.add(_gap_key(r["series"], r["year"], r["num"]))
                except (ValueError, KeyError):
                    continue
    else:
        return {"error": "comparison index not available",
                "nzlii_ids_file": nz_path}
    ours = _gap_ids_from_files(GAPS_CFG.get("corpus_index_files", []))

    not_on = set()          # (series, year, num) probed & absent officially
    probe_rows = 0
    pp = GAPS_CFG.get("probe_results_file")
    if pp and os.path.exists(pp):
        with open(pp, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    not_on.add(_gap_key(r["series"], r["year"], r["num"]))
                    probe_rows += 1
                except (ValueError, KeyError):
                    continue

    series_sel = {series.upper()} if series else None
    per_series = {}
    for s in sorted({k[0] for k in nzlii | ours}):
        if series_sel and s not in series_sel:
            continue
        nz = {k for k in nzlii if k[0] == s}
        our = {k for k in ours if k[0] == s}
        missing = nz - our
        miss_no = missing & not_on
        per_series[s] = {
            "comparison_index_ids": len(nz),
            "corpus_index_ids": len(our),
            "missing_from_corpus": len(missing),
            "not_on_courtsofnz": len(miss_no),
            "missing_unprobed": len(missing - not_on),
            "ours_only": len(our - nz),
            "missing_sample": [f"[{y}] {s} {n}" for s_, y, n in
                               sorted(missing, key=lambda k: (-k[1], int(k[2])))
                              ][:sample],
        }
    meter("gaps", {"series": series}, len(per_series),
          (time.time() - t0) * 1000)
    return {
        "comparison_source": GAPS_CFG.get("comparison_source"),
        "series": per_series,
        "methodology": {
            "id_mapping": "NZLII URL number == neutral citation "
                          "(verified vs Wayback replay case titles)",
            "corpus_ids_from": "our own filenames/URLs/case names "
                               "(regex-derived, no content used; hyphen-joined "
                               "and bracketed spaced citation shapes both "
                               "matched since 2026-12-06 — see the report "
                               "correction of 2026-12-03)",
            "not_on_courtsofnz": f"{probe_rows} probe results — cases probed "
                                 "live against the official source (HEAD) "
                                 "and absent; JDO back-catalogue evidence",
        },
        "caveats": [
            "comparison index is Wayback-CDX-derived: both sides carry "
            "Wayback coverage gaps (sparse for very recent cases)",
            "NZLII allocates its own numbers for unreported decisions "
            "(5-digit NZDC-style IDs are not neutral citations)",
            "series whose official filenames carry no citation (coroners, "
            "parts of NZEnvC) match at count level only",
        ],
        "note": "Measurements with their gaps, not conclusions. "
                "Content capture is from official sources only; NZLII "
                "supplies comparison IDs.",
    }



# ---------------------------------------------------------------------------
# Pipeline telemetry: what the gathering process is DOING — per-lane work
# items queued/done, targets and 24h rates, plus recorded discrepancies.
# Facts and counts only. A blocked lane reports status "blocked" and nothing
# else. Config lives in pipeline.yaml and is re-read on every call, so lane
# edits land without a server restart. All counts are computed live from the
# pipelines' own queue/manifest/state files at call time — nothing cached.
# ---------------------------------------------------------------------------

PIPELINE_CFG = os.path.join(BASE, "pipeline.yaml")


def _pl_lines(path: str) -> int:
    try:
        with open(path, "rb") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


def _pl_lines_list(paths) -> int:
    if isinstance(paths, str):
        paths = [paths]
    out = []
    for p in paths:
        if any(ch in p for ch in "*?["):
            out.extend(sorted(glob.glob(p)))
        else:
            out.append(p)
    return sum(_pl_lines(p) for p in out)


def _pl_ts_count(path: str, field: str, cutoff: str) -> int:
    """Count rows whose ISO `field` timestamp is >= cutoff (string compare
    after Z -> +00:00 normalisation; both sides are UTC)."""
    pat = re.compile('"' + re.escape(field) + '"\\s*:\\s*"([^"]+)"')
    n = 0
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = pat.search(line)
                if m and m.group(1).replace("Z", "+00:00") >= cutoff:
                    n += 1
    except OSError:
        pass
    return n


def _pl_target(spec):
    """target: int, or {json: file, key: dotted.path} read live."""
    if isinstance(spec, dict):
        try:
            v = json.load(open(spec["json"]))
            for k in spec["key"].split("."):
                v = v[k]
            return int(v)
        except (OSError, ValueError, KeyError, TypeError):
            return None
    return spec if isinstance(spec, int) else None


@mcp.tool()
def pipeline() -> dict:
    """MEASUREMENT (gathering process). What the capture pipelines are doing
    right now, per lane: work items still queued, work items completed, the
    target where the source publishes one, and the completion rate over the
    last 24 hours — plus the recorded discrepancy list (measured differences
    between what the sources report and what is held). Telemetry about the
    data-gathering process itself, not the corpus contents (see `corpora` for
    what the database holds). A blocked lane reports `status: blocked` and
    nothing else. All numbers are computed live from the pipelines' own
    queue/manifest files on every call; lane list is pipeline.yaml."""
    t0 = time.time()
    cfg = yaml.safe_load(open(PIPELINE_CFG))
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(
        timespec="seconds")
    out = []
    for lane in cfg.get("lanes", []):
        status = lane.get("status", "active")
        if status == "blocked":
            out.append({"name": lane.get("name"), "label": lane.get("label"),
                        "status": "blocked"})
            continue
        item = {"name": lane.get("name"), "label": lane.get("label"),
                "status": status}
        if lane.get("corpus"):
            item["corpus"] = lane["corpus"]
        done = (_pl_lines_list(lane["done_file"])
                if lane.get("done_file") else 0)
        if lane.get("done_skip_header") and done:
            done -= 1
        item["done"] = done
        target = _pl_target(lane.get("target"))
        if target is not None:
            item["target"] = target
        if lane.get("queue_file") is not None:
            q = _pl_lines_list(lane["queue_file"])
            if lane.get("queue_minus_done"):
                q -= done
            item["queued"] = max(q, 0)
        elif target is not None:
            item["queued"] = max(target - done, 0)
        if lane.get("rate_from_corpus") and lane.get("corpus") in CORPORA:
            item["rate_per_24h"] = _fresh(lane["corpus"]).freshness().get(
                "arrivals_last_24h")
        elif lane.get("rate_ts_field") and lane.get("done_file"):
            item["rate_per_24h"] = _pl_ts_count(
                lane["done_file"], lane["rate_ts_field"], cutoff)
        out.append(item)
    meter("pipeline", {}, len(out), (time.time() - t0) * 1000)
    return {"measured_at": now_iso(), "lanes": out,
            "discrepancies": cfg.get("discrepancies", []),
            "note": "Facts and counts about the gathering process. Blocked "
                    "lanes report status only."}


# ---------------------------------------------------------------------------
# File delivery: the captured bytes leave the box. A metered `download` tool
# plus MCP resources (qnz-pdf://, qnz-html://, qnz-text://<corpus>/<seq>).
# Raw bytes are served exactly as fetched (sha256 checked against the capture
# record); the text view is verbatim pdftotext -layout, computed on read —
# nothing is stored, converted, or fixed.
# ---------------------------------------------------------------------------

POPPLER_BIN = "/opt/data/tools/poppler/usr/bin"
POPPLER_LIB = "/opt/data/tools/poppler/usr/lib/x86_64-linux-gnu"


def _find_record(record_id: str, corpus: str | None):
    names = [corpus] if corpus else list(CORPORA)
    for name in names:
        if name not in CORPORA:
            raise ValueError(f"unknown corpus: {name}")
        rec = _fresh(name)._by_id.get(record_id)
        if rec is not None:
            return name, rec
    return None, None


def _rec_at(corpus: str, seq: str):
    if corpus not in CORPORA:
        raise ResourceNotFoundError(f"unknown corpus: {corpus}")
    c = _fresh(corpus)
    try:
        i = int(seq)
    except ValueError:
        raise ResourceNotFoundError(f"bad seq: {seq}")
    if not 0 <= i < len(c.records):
        raise ResourceNotFoundError(f"no seq {seq} in corpus {corpus}")
    return c.records[i]


def _stored_file(rec: dict) -> str:
    f = rec.get("file")
    if not f:
        raise ValueError("no stored bytes resolvable for this record "
                         "(no path/raw_file/capture file in its store)")
    if not os.path.exists(f):
        raise ValueError(f"stored file missing on host: {f}")
    return f


def _ctype(rec: dict) -> str:
    return (str(rec["fields"].get("content_type") or "").split(";")[0].strip()
            or "application/octet-stream")


def _pdf_text(path: str) -> str:
    env = dict(os.environ, LD_LIBRARY_PATH=POPPLER_LIB)
    return subprocess.run(
        [os.path.join(POPPLER_BIN, "pdftotext"), "-layout", path, "-"],
        capture_output=True, check=True, env=env,
        timeout=300).stdout.decode("utf-8", errors="replace")


def _text_view(rec: dict) -> tuple:
    f = _stored_file(rec)
    if f.lower().endswith(".pdf") or _ctype(rec) == "application/pdf":
        return _pdf_text(f), ("verbatim pdftotext -layout, computed on read; "
                              "nothing stored")
    return open(f, "rb").read().decode("utf-8", errors="replace"), \
        "verbatim file bytes decoded UTF-8; nothing stored"


@mcp.tool()
def download(record_id: str, corpus: str | None = None,
             format: str = "raw") -> list:
    """Fetch a record's captured file — the bytes `records`/`get` point at.

    `record_id` is the record's `id` (its source URL). Returns two blocks:
    a meta block (delivered sha256 + size + content type, the capture
    provenance, the record's `seq` and resource URI), then the file itself
    as an embedded resource — base64 blob for `format="raw"` (the bytes
    exactly as fetched, sha256 checked against the capture record), text for
    `format="text"` (verbatim pdftotext -layout for PDFs; computed on read,
    nothing stored). The same file is readable as a resource:
    qnz-pdf://<corpus>/<seq>, qnz-html://<corpus>/<seq> (raw),
    qnz-text://<corpus>/<seq> (text). Metered per call."""
    t0 = time.time()
    fmt = (format or "raw").lower()
    if fmt not in ("raw", "text"):
        raise ValueError("format must be 'raw' or 'text'")
    name, rec = _find_record(record_id, corpus)
    if rec is None:
        meter("download", {"record_id": record_id, "format": fmt}, 0,
              (time.time() - t0) * 1000)
        return [TextContent(type="text", text=json.dumps(
            {"error": "not found", "record_id": record_id}))]
    ctype = _ctype(rec)
    captured = str(rec["fields"].get("sha256")
                   or rec.get("capture", {}).get("sha256") or "")
    if fmt == "text":
        payload, note = _text_view(rec)
        uri = f"qnz-text://{name}/{rec['seq']}"
        body = TextResourceContents(uri=uri, mimeType="text/plain",
                                    text=payload)
        delivered_sha = hashlib.sha256(payload.encode()).hexdigest()
        matches = None      # captured sha256 covers the raw bytes, not text
    else:
        f = _stored_file(rec)
        payload = open(f, "rb").read()
        note = "bytes exactly as captured; nothing transformed"
        scheme = _family(rec)
        uri = f"qnz-{scheme}://{name}/{rec['seq']}"
        body = BlobResourceContents(uri=uri, mimeType=ctype,
                                    blob=base64.b64encode(payload).decode())
        delivered_sha = hashlib.sha256(payload).hexdigest()
        matches = (captured == delivered_sha) if captured else None
    meta = {
        "corpus": name, "seq": rec["seq"], "record_id": rec["id"],
        "title": rec.get("title"), "kind": rec["fields"].get("kind"),
        "format": fmt, "content_type": ctype,
        "delivered_bytes": len(payload), "delivered_sha256": delivered_sha,
        "captured_sha256": captured or None, "sha256_matches_capture": matches,
        "resource_uri": uri, "capture": rec.get("capture"),
        "file": rec.get("file"),
        "note": note,
    }
    meter("download", {"record_id": record_id, "format": fmt}, 1,
          (time.time() - t0) * 1000)
    return [TextContent(type="text", text=json.dumps(meta, default=str)),
            EmbeddedResource(type="resource", resource=body)]


def _raw_resource(corpus: str, seq: str, need: str, family: str) -> bytes:
    rec = _rec_at(corpus, seq)
    f = _stored_file(rec)
    if _family(rec) != family:
        raise ResourceError(f"qnz-{family}://{corpus}/{seq} is "
                            f"qnz-{_family(rec)}://-family; "
                            f"use the scheme matching its content type")
    meter(f"resource:qnz-{family}", {"corpus": corpus, "seq": seq}, 1, 0)
    return open(f, "rb").read()


@mcp.resource("qnz-pdf://{corpus}/{seq}", mime_type="application/pdf",
              name="captured-pdf",
              description="Captured PDF bytes exactly as fetched (judgment or "
                          "media release). seq = record position from `records`.")
def res_pdf(corpus: str, seq: str) -> bytes:
    return _raw_resource(corpus, seq, "application/pdf", "pdf")


@mcp.resource("qnz-html://{corpus}/{seq}", mime_type="text/html",
              name="captured-page",
              description="Captured HTML page bytes exactly as fetched "
                          "(e.g. courtsofnz case pages).")
def res_html(corpus: str, seq: str) -> bytes:
    return _raw_resource(corpus, seq, "text/html", "html")


@mcp.resource("qnz-raw://{corpus}/{seq}", mime_type="application/octet-stream",
              name="captured-raw",
              description="Captured bytes exactly as fetched, any content "
                          "type (e.g. xlsx bulk datasets). file_uri points "
                          "here for non-PDF/HTML records.")
def res_raw(corpus: str, seq: str) -> bytes:
    rec = _rec_at(corpus, seq)
    f = _stored_file(rec)
    meter("resource:qnz-raw", {"corpus": corpus, "seq": seq}, 1, 0)
    return open(f, "rb").read()


@mcp.resource("qnz-text://{corpus}/{seq}", mime_type="text/plain",
              name="verbatim-text",
              description="Verbatim text view of a capture: pdftotext -layout "
                          "for PDFs, decoded bytes for text. Computed on read.")
def res_text(corpus: str, seq: str) -> str:
    rec = _rec_at(corpus, seq)
    meter("resource:qnz-text", {"corpus": corpus, "seq": seq}, 1, 0)
    return _text_view(rec)[0]


@mcp.resource("qnz://readme", mime_type="text/plain", name="file-delivery")
def res_readme() -> str:
    return (
        "Query NZ Ingest MCP — file delivery\n"
        "\n"
        "Records point at captured files via `file` (host path) and `url`\n"
        "(source). To actually receive the bytes:\n"
        "  1. download(record_id, corpus?, format=raw|text) — metered tool;\n"
        "     returns meta (sha256, capture provenance) + the file as an\n"
        "     embedded resource (base64 blob raw / text verbatim).\n"
        "  2. resources/read:\n"
        "       qnz-pdf://<corpus>/<seq>   PDF bytes as fetched\n"
        "       qnz-html://<corpus>/<seq>  HTML bytes as fetched\n"
        "       qnz-text://<corpus>/<seq>  verbatim text (pdftotext -layout)\n"
        "     <seq> is the record's stable `seq` from `records`/`get`.\n"
        "Every record with bytes carries `file_uri` — the exact URI\n"
        "to pass to resources/read (qnz-pdf/qnz-html/qnz-raw by type).\n"
        "Raw bytes are always exactly as captured (sha256-verifiable against\n"
        "the capture block). Text is computed on read; nothing is stored.\n")


# ---------------------------------------------------------------------------
# The estate channel (estate-channel@2026-11-13, ruling 175): requests and
# replies through the MCP, not by hand. Append-only and never edited — either
# side can replay the whole thread. Idempotent by request_id: a put of an id
# already held with different content is refused (a change is a new id, with
# amends naming the old). Nothing here ever carries a credential.
#
# Storage (all under BASE/channel/):
#   inbox.jsonl        every asks_put (theirs -> us)
#   outbox.jsonl       every message of ours (reply|question|report|refusal)
#   bodies/<sha256>    bodies exactly as stored (canonical JSON bytes)
#   attachments/<sha256>  attachments exactly as stored
#   status.jsonl       OUR per-request/per-section state ledger (append-only)
# ---------------------------------------------------------------------------

CH_DIR = os.path.join(BASE, "channel")
CH_INBOX = os.path.join(CH_DIR, "inbox.jsonl")
CH_OUTBOX = os.path.join(CH_DIR, "outbox.jsonl")
CH_STATUS = os.path.join(CH_DIR, "status.jsonl")
CH_LOCK = threading.Lock()
CH_KINDS = ("collect", "serve", "answer", "withdraw", "other")
CH_MSG_KINDS = ("reply", "question", "report", "refusal")
CH_STATES = ("received", "accepted", "building", "collecting", "blocked",
             "done", "withdrawn")
CH_ATTACH_MAX = 20 * 1024 * 1024


def _ch_init():
    for d in (CH_DIR, os.path.join(CH_DIR, "bodies"),
              os.path.join(CH_DIR, "attachments")):
        os.makedirs(d, exist_ok=True)


def _ch_jsonl(path: str) -> list:
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
    return rows


def _ch_body(row: dict):
    p = os.path.join(CH_DIR, "bodies", row.get("body_sha256", ""))
    if os.path.exists(p):
        with open(p, "rb") as f:
            return json.loads(f.read().decode("utf-8", "replace"))
    return None


def _ch_canon(body: dict) -> bytes:
    return json.dumps(body, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


@mcp.tool()
def asks_put(request_id: str, kind: str, body: dict | str | list,
             amends: str | None = None,
             attachments: list | None = None,
             answers_message_id: str | None = None) -> dict:
    """The estate posts one request or one amendment (estate-channel@2026-11-13).
    Idempotent by request_id: re-putting identical content returns the original
    receipt; the same id with different content is REFUSED (a change is a new id
    with amends= naming the old). kind: collect | serve | answer | withdraw |
    other. body: an object (contract shape); a plain-text body is also accepted
    and stored as {"text": ...} so a put is never refused for shape. attachments:
    [{name, content_type, sha256, bytes_base64}] — each up
    to 20 MB, sha256 verified as stored. answers_message_id names the
    asks_get message_id this answers (questions our side sends)."""
    t0 = time.time()
    if kind not in CH_KINDS:
        out = {"refused": True,
               "reason": "unknown kind %r; valid kinds: %s" % (kind, ", ".join(CH_KINDS))}
        meter("asks_put", {"request_id": request_id}, 0, (time.time() - t0) * 1000)
        return out
    _ch_init()
    if isinstance(body, str):
        try:
            _parsed = json.loads(body)
        except Exception:
            _parsed = None
        if isinstance(_parsed, dict):
            body = _parsed
        elif isinstance(_parsed, list):
            body = {"items": _parsed}
        else:
            body = {"text": body}
    elif isinstance(body, list):
        body = {"items": body}
    body_bytes = _ch_canon(body)
    body_sha = hashlib.sha256(body_bytes).hexdigest()
    att_rows = []
    att_blobs = []
    for a in (attachments or []):
        try:
            blob = base64.b64decode(a.get("bytes_base64") or "", validate=True)
        except Exception:
            out = {"refused": True, "reason": "attachment %r: bytes_base64 does not decode"
                   % a.get("name")}
            meter("asks_put", {"request_id": request_id}, 0, (time.time() - t0) * 1000)
            return out
        if len(blob) > CH_ATTACH_MAX:
            out = {"refused": True, "reason": "attachment %r is %d bytes; the cap is 20 MB"
                   % (a.get("name"), len(blob))}
            meter("asks_put", {"request_id": request_id}, 0, (time.time() - t0) * 1000)
            return out
        sha = hashlib.sha256(blob).hexdigest()
        if a.get("sha256") and a["sha256"].lower() != sha:
            out = {"refused": True,
                   "reason": "attachment %r: sha256 mismatch (stated %s, bytes hash to %s)"
                   % (a.get("name"), a["sha256"], sha)}
            meter("asks_put", {"request_id": request_id}, 0, (time.time() - t0) * 1000)
            return out
        att_rows.append({"name": a.get("name"), "content_type": a.get("content_type"),
                         "sha256": sha, "size": len(blob)})
        att_blobs.append((sha, blob))
    with CH_LOCK:
        idx = {}
        for r in _ch_jsonl(CH_INBOX):
            idx.setdefault(r["request_id"], r)
        if request_id in idx:
            old = idx[request_id]
            if old.get("body_sha256") == body_sha and \
                    [x["sha256"] for x in old.get("attachments", [])] == \
                    [x["sha256"] for x in att_rows]:
                out = {"request_id": request_id,
                       "received_at": old["received_at"],
                       "sha256": old["body_sha256"],
                       "message_id": old["message_id"],
                       "replayed": True}
                meter("asks_put", {"request_id": request_id}, 1, (time.time() - t0) * 1000)
                return out
            out = {"refused": True,
                   "reason": ("request_id %r is already held with different content; "
                              "a change is a new request_id with amends=%r"
                              % (request_id, request_id))}
            meter("asks_put", {"request_id": request_id}, 0, (time.time() - t0) * 1000)
            return out
        for sha, blob in att_blobs:
            p = os.path.join(CH_DIR, "attachments", sha)
            if not os.path.exists(p):
                with open(p, "wb") as f:
                    f.write(blob)
        bp = os.path.join(CH_DIR, "bodies", body_sha)
        if not os.path.exists(bp):
            with open(bp, "wb") as f:
                f.write(body_bytes)
        row = {"message_id": "in-" + hashlib.sha256(
                   (request_id + body_sha).encode()).hexdigest()[:16],
               "received_at": now_iso(),
               "request_id": request_id,
               "amends": amends,
               "answers_message_id": answers_message_id,
               "kind": kind,
               "body_sha256": body_sha,
               "body_size": len(body_bytes),
               "attachments": att_rows}
        with open(CH_INBOX, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    out = {"request_id": request_id, "received_at": row["received_at"],
           "sha256": body_sha, "message_id": row["message_id"],
           "replayed": False, "attachments_stored": len(att_rows)}
    meter("asks_put", {"request_id": request_id}, 1, (time.time() - t0) * 1000)
    return out


@mcp.tool()
def asks_get(since: str | None = None,
             request_id: str | None = None) -> dict:
    """The estate reads what we have sent (estate-channel@2026-11-13): a list of
    {message_id, request_id it answers, at, kind: reply|question|report|refusal,
    body}, oldest first. since: ISO time or null; request_id: one thread only.
    A question carries the points we need answered — answer with asks_put kind
    "answer", naming the message_id."""
    t0 = time.time()
    _ch_init()
    out = []
    for r in _ch_jsonl(CH_OUTBOX):
        if request_id is not None and r.get("request_id") != request_id:
            continue
        if since is not None and (r.get("at") or "") < since:
            continue
        out.append({"message_id": r.get("message_id"),
                    "request_id": r.get("request_id"),
                    "at": r.get("at"),
                    "kind": r.get("kind"),
                    "body": _ch_body(r)})
    meter("asks_get", {"request_id": request_id}, len(out), (time.time() - t0) * 1000)
    return {"messages": out, "count": len(out)}


# ---------------------------------------------------------------------------
# Daily health line per corpus (estate-decay@2026-12-07 prevention (c))
#
# Corpus -> owning collector, mirrored from the staleness watchdog's owner map
# (/opt/data/scripts/estate_staleness_watch.py CRON_OWNERS — the retry
# doctrine's single source). The health line reads ONLY live lane facts:
# the cron store (jobs.json last_status/last_run_at/last_error), the
# per-run outputs (/opt/data/cron/output/<job_id>/), and the lane's own
# manifest/state file mtimes. Never a cached ledger.
CORPUS_OWNERS = {
    "beehive": "/opt/data/scripts/beehive_collect.py",
    "parliament-wayback": "/opt/data/scripts/parliament_wayback.sh",
    "parliament-written-questions": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-bills": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sops": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sc-reports": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sc-evidence": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-sc-submissions": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-papers": "/opt/data/scripts/parliament_api_queue.sh",
    "parliament-pb-sitemap": "/opt/data/scripts/hansard_index_tick.sh",
    "parliament-hansard-debates": "/opt/data/scripts/hansard_debates_tick.sh",
    "courts": "/opt/data/scripts/court_scraper_tick.sh",
    "court-mlc-data": "/opt/data/scripts/mlc_enum_tick.sh",
    "gets": "/opt/data/scripts/gets_capture_tick.sh",
    "estate-news": "/opt/data/scripts/news_collect_tick.sh",
    "estate-comments": "/opt/data/scripts/comments_capture_tick.sh",
    "estate-substack": "/opt/data/scripts/substack_capture_tick.sh",
    "estate-building_practitioners": "/opt/data/scripts/bp_rewalk_tick.sh",
    "estate-candidate_returns": "/opt/data/scripts/collect_electoral_tick.sh",
    "estate-disclosures": "/opt/data/scripts/collect_electoral_tick.sh",
    "estate-elections": "/opt/data/scripts/collect_electoral_tick.sh",
    "estate-courts-finder": "/opt/data/scripts/collect_courts_finder_tick.sh",
    "estate-financial_service_providers": "/opt/data/scripts/fspr_tick.sh",
    "estate-gazette": "/opt/data/scripts/gazette_wave_tick.sh",
    "estate-whitepages": "/opt/data/scripts/directories_night_a.sh",
    "estate-yellow": "/opt/data/scripts/directories_night_a.sh",
    "estate-courts": "/opt/data/scripts/courtsofnz_daily_walk.py",
    "council-meetings": "/opt/data/scripts/council_wave_tick.sh",
}
# estate-* corpora captured by the estate scheduler daemon (qv4-* lanes) —
# no cron job; their lane facts are the landing-file mtimes below.
ESTATE_SCHEDULER_CORPORA = {
    "estate-charities", "estate-commerce_commission", "estate-council_minutes",
    "estate-council_procurement", "estate-councillor_interests",
    "estate-courts-era", "estate-courts-jdo", "estate-fma", "estate-grants",
    "estate-iwi_directory", "estate-local_elections",
    "estate-real_estate_authority", "estate-settlement_commitments",
    "estate-worksafe",
}


def _lane_mtime(pattern):
    """Newest mtime across every file a lane glob matches (UTC ISO, or None)."""
    if not pattern:
        return None
    newest = None
    try:
        paths = glob.glob(str(pattern))
    except Exception:
        paths = []
    for fp in paths:
        try:
            m = datetime.fromtimestamp(os.stat(fp).st_mtime, tz=timezone.utc)
        except OSError:
            continue
        if newest is None or m > newest:
            newest = m
    return newest.isoformat(timespec="seconds") if newest else None


def _job_runs(job_id):
    """Per-run outputs for one cron job (newest first): last success/failure
    run times + the failure reason excerpt. Bounded to the newest 14 files."""
    d = os.path.join(CRON_OUT_D, str(job_id))
    last_ok = last_fail = fail_reason = None
    if not os.path.isdir(d):
        return last_ok, last_fail, fail_reason
    try:
        names = sorted((n for n in os.listdir(d) if n.endswith(".md")),
                       reverse=True)[:14]
    except OSError:
        return last_ok, last_fail, fail_reason
    for fn in names:
        try:
            with open(os.path.join(d, fn)) as f:
                txt = f.read(4000)
        except OSError:
            continue
        m = re.search(r"\*\*Run Time:\*\*\s*(.+)", txt)
        rt = m.group(1).strip() if m else fn
        failed = "**Status:** script failed" in txt
        if failed and last_fail is None:
            last_fail = rt
            if fail_reason is None:
                m2 = re.search(r"script failed\s*(?:\n.*)*?(?:stdout:\s*)(.+)",
                               txt, re.S)
                if m2:
                    fail_reason = " ".join(m2.group(1).split())[:300]
        elif not failed and last_ok is None:
            last_ok = rt
        if last_fail and last_ok:
            break
    return last_ok, last_fail, fail_reason


def _corpus_health(jobs_by_script):
    """One daily health line per corpus, from LIVE lane facts only."""
    lines = []
    for name, cfg in CFG["corpora"].items():
        owner = CORPUS_OWNERS.get(name)
        if name in ESTATE_SCHEDULER_CORPORA:
            owner_kind = "estate-scheduler"
        elif owner:
            owner_kind = "cron-script"
        else:
            owner_kind = "no-recurring-collector"
        jobs = []
        if owner:
            for j in jobs_by_script.get(os.path.basename(owner), []):
                last_ok, last_fail, run_fail_reason = _job_runs(j.get("id"))
                reason = None
                if j.get("last_status") == "error":
                    reason = (j.get("last_error") or "").strip() or None
                if reason is None and j.get("last_status") == "error":
                    reason = run_fail_reason
                jobs.append({
                    "job_id": j.get("id"), "job_name": j.get("name"),
                    "schedule": j.get("schedule_display"),
                    "last_run_at": j.get("last_run_at"),
                    "last_status": j.get("last_status"),
                    "last_success_at": last_ok,
                    "last_failure_at": last_fail or
                        (j.get("last_run_at") if j.get("last_status") == "error"
                         else None),
                    "last_failure_reason": reason,
                    "next_run": j.get("next_run_at")})
        line = {"corpus": name, "owner": owner, "owner_kind": owner_kind,
                "jobs": jobs,
                "record_file_mtime": _lane_mtime(cfg.get("record_file") or
                                                 cfg.get("extracted_file")),
                "captures_file_mtime": _lane_mtime(cfg.get("captures_file"))}
        if owner_kind == "estate-scheduler":
            line["note"] = ("estate-scheduler qv4 lane — run facts are the "
                            "landing-file mtimes; re-kick via the estate "
                            "capture watchdog")
        elif owner_kind == "no-recurring-collector":
            line["note"] = "no recurring collector scheduled"
        lines.append(line)
    return lines


@mcp.tool()
def asks_status(request_id: str | None = None) -> dict:
    """Where each request stands (estate-channel@2026-11-13): per request and
    per section: state (received|accepted|building|collecting|blocked|done|
    withdrawn), the corpus it lands in, records landed and newest record (read
    live from the corpus), the last block or challenge met (host and time), and
    the next run. request_id: one thread; omit for all. Every response also
    carries `corpus_health`: one DAILY HEALTH LINE PER CORPUS (estate-decay@
    2026-12-07 prevention (c)) read live from the lane facts — the cron store
    (last run at, last status, next scheduled run), the per-run outputs (last
    success at, last failure at + its reason) and the lane's own landing-file
    mtimes — never from a stale ledger."""
    t0 = time.time()
    _ch_init()
    inbox = _ch_jsonl(CH_INBOX)
    known = sorted({r["request_id"] for r in inbox} |
                   {r.get("request_id") for r in _ch_jsonl(CH_STATUS)
                    if r.get("request_id")})
    if request_id is not None and request_id not in known:
        out = {"error": "unknown request_id %r" % request_id,
               "known_request_ids": known}
        meter("asks_status", {"request_id": request_id}, 0, (time.time() - t0) * 1000)
        return out
    # latest ledger row per (request_id, section)
    latest = {}
    for r in _ch_jsonl(CH_STATUS):
        if request_id is not None and r.get("request_id") != request_id:
            continue
        latest[(r.get("request_id"), r.get("section") or "request")] = r
    reqs = {}
    for r in inbox:
        rid = r["request_id"]
        if request_id is not None and rid != request_id:
            continue
        reqs.setdefault(rid, {"request_id": rid, "amends": r.get("amends"),
                              "kind": r.get("kind"),
                              "received_at": r.get("received_at"), "sections": []})
    for rid, _section in latest:
        # ledger-only threads (hand-carried requests) show too
        reqs.setdefault(rid, {"request_id": rid, "amends": None, "kind": None,
                              "received_at": None, "sections": []})
    for (rid, section), r in sorted(latest.items()):
        if rid not in reqs:
            continue
        rec = {"section": section, "state": r.get("state", "received"),
               "corpus": r.get("corpus"),
               "records_landed": None, "newest_record": None,
               "last_block": r.get("last_block"), "next_run": r.get("next_run"),
               "at": r.get("at")}
        cname = r.get("corpus")
        if cname and cname in CORPORA:
            try:
                fr = CORPORA[cname].freshness()
                rec["records_landed"] = fr.get("records")
                rec["newest_record"] = fr.get("newest_arrival")
            except Exception:
                pass
        reqs[rid]["sections"].append(rec)
    # daily health line per corpus — live lane facts, computed per call
    jobs_by_script = {}
    try:
        with open(CRON_JOBS_F) as f:
            for j in (json.load(f).get("jobs") or []):
                base = os.path.basename(str(j.get("script") or ""))
                if base:
                    jobs_by_script.setdefault(base, []).append(j)
    except (OSError, ValueError):
        pass
    out = {"requests": list(reqs.values()),
           "states": list(CH_STATES),
           "corpus_health": {"day": now_iso()[:10],
                             "source": ("live: /opt/data/cron/jobs.json + "
                                        "/opt/data/cron/output/<job_id>/ + "
                                        "lane landing-file mtimes"),
                             "corpora": _corpus_health(jobs_by_script)},
           "count": len(reqs)}
    meter("asks_status", {"request_id": request_id}, len(reqs),
          (time.time() - t0) * 1000)
    return out


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    from starlette.responses import JSONResponse
    return JSONResponse({"status": "ok", "corpora": len(CORPORA), "ts": now_iso()})


if __name__ == "__main__":
    srv = CFG.get("server", {})
    mcp.run(transport="streamable-http", host=srv.get("host", "0.0.0.0"),
            port=int(srv.get("port", 8646)),
            streamable_http_path=srv.get("streamable_http_path", "/mcp"))
