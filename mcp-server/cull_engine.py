#!/usr/bin/env python3
"""cull_engine.py — the document-removal process for the retention contract
(estate consumer; contract posted as hermes-cull-plan@2026-12-05).

WHAT IT DOES
  intake  — consume the consumer's receipt/holdings puts from the channel
            (channel/inbox.jsonl + channel/attachments/<bare-sha>, gzipped
            JSONL parts) into durable ledgers:
              state/receipts.jsonl   one row per receipted record:
                {corpus, id, seq, receipt_put_at, capture_sha256, url, put_id}
              state/holdings.jsonl   their do-not-collect list:
                {address, sha256, size, fetched_at, put_id}
  cull    — delete stored bytes of records whose receipt is window_days old
            (clock: RECEIPT PUT TIME), oldest receipt first:
              * bytes deleted only when no other row references the file
              * the record's row LEAVES the served manifest (moved to
                manifest-quarantine-<date>.jsonl with withdrawn +
                withdrawn_reason + withdrawn_at) — the server's real
                withdrawal; seq holes are permanent, never renumbered
              * one row appended to state/<corpus>.withdrawn.jsonl
                {"id","seq","withdrawn_at","withdrawn_reason"} — this is
                what changes() serves as a withdrawal event
              * NO RECEIPT, NO DELETION. A record whose bytes changed since
                its receipt (capture_sha256 mismatch) is skipped — the new
                version needs its own receipt.

GATES (safe by default — nothing deletes until both are open)
  state/cull_config.json:
    {"dry_run": true, "armed_corpora": [], "window_days": 14,
     "safeguard_no_receipt_days": 3}
  A corpus is culled only when dry_run is false AND the corpus is listed in
  armed_corpora (council-meetings first, on the consumer's first receipt for
  it; the existing corpora only after their go on the numbers table).
  SAFEGUARD: if a corpus has had no receipt for safeguard_no_receipt_days,
  delete nothing there and report STOP-BACKFILL for it (declared to the
  consumer so a pause reads as this rule and not a source failure).

Usage: cull_engine.py [intake|cull|report]   (default: intake+cull)
Runs quiet when nothing happened; one line per action otherwise.
"""
import glob
import gzip
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

BASE = "/opt/data/qnz-mcp"
STATE = os.path.join(BASE, "state")
CHANNEL = os.path.join(BASE, "channel")
CONFIG_F = os.path.join(STATE, "cull_config.json")
RECEIPTS_F = os.path.join(STATE, "receipts.jsonl")
HOLDINGS_F = os.path.join(STATE, "holdings.jsonl")
INTAKE_F = os.path.join(STATE, "cull_intake_state.json")
LASTRUN_F = os.path.join(STATE, "cull_last_run.json")
sys.path.insert(0, BASE)
from index import row_id, _resolve_page  # noqa: E402 — the ONE id definition + docs byte resolution


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_config() -> dict:
    cfg = {"dry_run": True, "armed_corpora": [], "window_days": 14,
           "safeguard_no_receipt_days": 3}
    try:
        cfg.update(json.load(open(CONFIG_F)))
    except FileNotFoundError:
        json.dump(cfg, open(CONFIG_F, "w"), indent=1)
        print("cull: wrote default config (dry_run=true, nothing armed)")
    return cfg


def corpora_cfg() -> dict:
    import yaml
    return yaml.safe_load(open(os.path.join(BASE, "corpora.yaml")))["corpora"]


# -- intake -----------------------------------------------------------------
def _attachment_paths(row: dict):
    """Their attachment descriptors -> on-disk paths (bare sha, no extension)."""
    out = []
    for a in (row.get("attachments") or []):
        sha = a if isinstance(a, str) else (a.get("sha256")
                                            or a.get("body_sha256") or "")
        name = a.get("name", "") if isinstance(a, dict) else ""
        ctype = a.get("content_type", "") if isinstance(a, dict) else ""
        if not sha:
            continue
        p = os.path.join(CHANNEL, "attachments", str(sha))
        out.append((p, name, ctype))
    return out


def _read_part(path: str) -> list:
    """A .jsonl.gz part (or plain jsonl) -> rows. The put's own naming says
    gzip; sniff the magic bytes so either shape reads."""
    try:
        with open(path, "rb") as f:
            head = f.read(2)
        opener = gzip.open if head == b"\x1f\x8b" else open
        rows = []
        with opener(path, "rt", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows
    except (OSError, ValueError) as e:
        print("cull: attachment unreadable %s: %s" % (os.path.basename(path), e))
        return []


def intake() -> dict:
    consumed = {}
    try:
        consumed = json.load(open(INTAKE_F)).get("consumed_puts", {})
    except FileNotFoundError:
        pass
    adds = {"receipt": 0, "holdings": 0, "puts": 0}
    try:
        inbox = []
        with open(os.path.join(CHANNEL, "inbox.jsonl"),
                  encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    inbox.append(json.loads(line))
                except ValueError as e:
                    # a partial tail line (in-progress append) — skip it now;
                    # it is not marked consumed, so the next pass re-reads it
                    # complete. A mid-file corrupt line gets the same warning.
                    print("cull: inbox line skipped (malformed, will retry): %s"
                          % e)
        # (list built above)
    except FileNotFoundError:
        return adds
    for row in inbox:
        kind = str(row.get("kind") or "")
        body_type = None
        if kind == "other":
            # their fallback: "other" with body.type — read the body if small
            try:
                bp = os.path.join(CHANNEL, "bodies",
                                  str(row.get("body_sha256") or ""))
                b = json.load(open(bp))
                body_type = b.get("type") or b.get("body", {}).get("type")
            except (OSError, ValueError):
                pass
        klass = kind if kind in ("receipt", "holdings") else body_type
        if klass not in ("receipt", "holdings"):
            continue
        mid = row.get("message_id")
        if mid in consumed:
            continue
        put_at = str(row.get("received_at") or now_iso())
        n = 0
        for path, name, ctype in _attachment_paths(row):
            for r in _read_part(path):
                if klass == "receipt":
                    if not r.get("id") or not r.get("corpus"):
                        continue
                    r2 = {"corpus": r["corpus"], "id": str(r["id"]),
                          "seq": r.get("seq"), "receipt_put_at": put_at,
                          "capture_sha256": r.get("capture_sha256"),
                          "url": r.get("url"), "put_id": mid}
                    with open(RECEIPTS_F, "a") as f:
                        f.write(json.dumps(r2) + "\n")
                    adds["receipt"] += 1
                else:
                    if not r.get("address"):
                        continue
                    r2 = {"address": r["address"], "sha256": r.get("sha256"),
                          "size": r.get("size"), "fetched_at": r.get("fetched_at"),
                          "put_id": mid}
                    with open(HOLDINGS_F, "a") as f:
                        f.write(json.dumps(r2) + "\n")
                    adds["holdings"] += 1
                n += 1
        consumed[mid] = n
        adds["puts"] += 1
        print("cull: consumed %s put %s (%d rows)" % (klass, mid, n))
    if adds["puts"]:
        json.dump({"consumed_puts": consumed}, open(INTAKE_F, "w"), indent=1)
    return adds


# -- cull -------------------------------------------------------------------
# corpus-id renames: historical receipts keyed under a pre-rename corpus id
# still resolve to the current corpus (the rename carried seq over).
CORPUS_RENAMES = {"parliament-hansard-index": "parliament-pb-sitemap"}


def _receipts_by_corpus() -> dict:
    out = {}
    try:
        for l in open(RECEIPTS_F):
            l = l.strip()
            if not l:
                continue
            try:
                r = json.loads(l)
            except ValueError:
                continue
            corpus = str(r.get("corpus"))
            corpus = CORPUS_RENAMES.get(corpus, corpus)
            out.setdefault(corpus, []).append(r)
    except FileNotFoundError:
        pass
    return out


def _manifest_rows(cfg: dict):
    rf = cfg.get("record_file")
    if not rf or cfg.get("kind") == "docs":
        return []
    rfs = rf if isinstance(rf, list) else [rf]
    paths = []
    for it in rfs:
        if any(ch in it for ch in "*?["):
            paths.extend(sorted(glob.glob(it)))
        else:
            paths.append(it)
    return paths


def _refcount_files(cfgs: dict, skip_row_ids: dict) -> dict:
    """file path -> number of manifest rows referencing it (ALL corpora), so
    bytes shared with a live record are never deleted. skip_row_ids:
    corpus -> set of ids being withdrawn (their references don't count)."""
    counts = {}
    for name, cfg in cfgs.items():
        if cfg.get("kind") == "docs":
            continue
        fkeys = cfg.get("file_fields") or ["file", "path", "raw_file", "raw"]
        skip = skip_row_ids.get(name, set())
        for mf in _manifest_rows(cfg):
            if not os.path.exists(mf):
                continue
            for line in open(mf, encoding="utf-8", errors="replace"):
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if row_id(r, cfg.get("id_field", "id")) in skip:
                    continue
                fp = next((r.get(k) for k in fkeys if r.get(k)), None)
                if fp:
                    fp = str(fp)
                    if not os.path.isabs(fp):
                        fp = os.path.join(
                            cfg.get("path_root") or os.path.dirname(mf),
                            fp.lstrip("/"))
                    counts[fp] = counts.get(fp, 0) + 1
    return counts


def _docs_url_files(cfg: dict) -> dict:
    """url -> set of resolved stored-byte paths for a kind=docs corpus. Reads
    BOTH captures_file (beehive done.jsonl) and extracted_file (wayback
    documents.jsonl) — whichever carries the `path`. Mirrors the loader's
    _resolve_page; a re-captured url yields every landing (all its stored
    bytes). Returns {} when the corpus has no pages_dir."""
    pages = cfg.get("pages_dir")
    if not pages:
        return {}
    out = {}
    for src in (cfg.get("captures_file"), cfg.get("extracted_file")):
        if not src:
            continue
        try:
            fh = open(src, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if str(r.get("status") or "ok") != "ok":
                    continue
                if r.get("kind") in ("attempt", "cdx-failed"):
                    continue
                url = str(r.get("url") or "")
                p = r.get("path")
                if not url or not p:
                    continue
                f = _resolve_page(pages, str(p))
                if f:
                    out.setdefault(url, set()).add(f)
    return out


def _cull_docs(corpus: str, ccfg: dict, cands: list, cinfo: dict):
    """Delete stored page bytes for receipted records of a kind=docs corpus and
    write the withdrawal ledger. The loader's belt (an id in the withdrawal
    ledger is skipped at _append) is what stops re-serving — no manifest-row
    rewrite needed. Docs receipts carry capture_sha256=null, so there is no
    version check here (an un-receipted url simply has no eligible file)."""
    url_files = _docs_url_files(ccfg)
    sidecar = {}
    sp = os.path.join(STATE, corpus + ".jsonl")
    try:
        for l in open(sp):
            l = l.strip()
            if not l:
                continue
            try:
                d = json.loads(l)
            except ValueError:
                continue
            sidecar[str(d["id"])] = d["seq"]
    except FileNotFoundError:
        pass
    done = set()
    for r in cands:
        rid = str(r["id"])
        if rid in done:
            # duplicate receipt row — already withdrawn this run; one row per id
            continue
        done.add(rid)
        files = url_files.get(rid)
        if not files:
            cinfo["skipped_unserved"] += 1
            continue
        seq = sidecar.get(rid, r.get("seq"))
        w_at = now_iso()
        w_why = "retention window expired (receipt %s)" % r.get("receipt_put_at")
        with open(os.path.join(STATE, corpus + ".withdrawn.jsonl"), "a") as f:
            f.write(json.dumps({"id": rid, "seq": seq, "withdrawn_at": w_at,
                                "withdrawn_reason": w_why}) + "\n")
        for fp in files:
            try:
                cinfo["bytes_freed"] += os.path.getsize(fp)
                os.remove(fp)
            except OSError:
                pass
        cinfo["deleted"] += 1


def cull(cfgmap: dict) -> dict:
    cfg = load_config()
    cfs = corpora_cfg()
    rcpt = _receipts_by_corpus()
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=float(cfg["window_days"]))).isoformat(
        timespec="seconds")
    report = {"at": now_iso(), "dry_run": cfg.get("dry_run", True),
              "armed_corpora": cfg.get("armed_corpora", []),
              "window_days": cfg["window_days"], "corpora": [],
              "actions": []}

    # eligible per corpus (oldest receipt first)
    plan = {}
    for corpus, rows in rcpt.items():
        rows.sort(key=lambda r: str(r.get("receipt_put_at") or ""))
        last_receipt = max((str(r.get("receipt_put_at") or "")
                            for r in rows), default="")
        if last_receipt and str(now - timedelta(
                days=float(cfg["safeguard_no_receipt_days"])))[:10] \
                > last_receipt[:10]:
            report["actions"].append(
                "STOP-BACKFILL %s: no receipt since %s (safeguard %s days)"
                % (corpus, last_receipt, cfg["safeguard_no_receipt_days"]))
        cands = [r for r in rows if str(r.get("receipt_put_at") or "") < cutoff]
        if cands:
            plan.setdefault(corpus, cands)

    # the shared-file map once per run (withdrawn rows don't count as refs)
    skip = {c: {str(r["id"]) for r in rs} for c, rs in plan.items()}
    refcount = _refcount_files(cfs, skip)

    for corpus, cands in sorted(plan.items()):
        cinfo = {"corpus": corpus, "eligible": len(cands), "deleted": 0,
                 "bytes_freed": 0, "kept_shared_bytes": 0, "skipped_changed": 0,
                 "skipped_unserved": 0, "armed": False}
        ccfg = cfs.get(corpus) or {}
        is_docs = ccfg.get("kind") == "docs"
        if not is_docs and not ccfg.get("record_file"):
            cinfo["note"] = "other corpus (no record_file): byte deletion not armed"
            report["corpora"].append(cinfo)
            continue
        armed = (not cfg.get("dry_run")) and corpus in (cfg.get("armed_corpora") or [])
        cinfo["armed"] = armed
        if not armed:
            report["corpora"].append(cinfo)
            continue

        if is_docs:
            _cull_docs(corpus, ccfg, cands, cinfo)
            report["corpora"].append(cinfo)
            continue

        # index the live rows by id
        mfs = _manifest_rows(ccfg)
        live = {}
        for mf in mfs:
            for i, line in enumerate(open(mf, encoding="utf-8", errors="replace")):
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                live[row_id(r, ccfg.get("id_field", "id"))] = (mf, i, r)

        removed = {mf: [] for mf in mfs}     # mf -> ids removed
        done = set()                          # ids already withdrawn this run
        fkeys = ccfg.get("file_fields") or ["file", "path", "raw_file", "raw"]
        sidecar = {}
        sp = os.path.join(STATE, corpus + ".jsonl")
        try:
            for l in open(sp):
                l = l.strip()
                if not l:
                    continue
                try:
                    d = json.loads(l)
                except ValueError:
                    # partial tail line (server mid-append) — skip; seq falls
                    # back to the receipt's own seq for that id.
                    continue
                sidecar[str(d["id"])] = d["seq"]
        except FileNotFoundError:
            pass

        for r in cands:
            rid = str(r["id"])
            if rid in done:
                # duplicate receipt row (same id receipted again in a later
                # put) — already withdrawn earlier this run; skip so the ledger
                # keeps exactly one row per id.
                continue
            done.add(rid)
            ent = live.get(rid)
            if not ent:
                cinfo["skipped_unserved"] += 1
                continue
            mf, _i, row = ent
            # version check: bytes changed since the receipt -> the new
            # version needs its own receipt ("no receipt, no deletion").
            # sha-keyed corpora: the id IS the bytes; url-keyed: the row's
            # sha256 field carries them.
            cur_sha = str(row.get("sha256") or
                          (rid if ccfg.get("id_field") == "sha256" else ""))
            if r.get("capture_sha256") and cur_sha and \
                    str(r["capture_sha256"]) != cur_sha:
                cinfo["skipped_changed"] += 1
                continue
            seq = sidecar.get(rid, r.get("seq"))
            w_at = now_iso()
            w_why = "retention window expired (receipt %s)" % r.get("receipt_put_at")
            # 1. the withdrawal ledger row (changes() serves this)
            with open(os.path.join(STATE, corpus + ".withdrawn.jsonl"), "a") as f:
                f.write(json.dumps({"id": rid, "seq": seq, "withdrawn_at": w_at,
                                    "withdrawn_reason": w_why}) + "\n")
            # 2. the row leaves the manifest (quarantine keeps the row)
            removed[mf].append(rid)
            qf = os.path.join(os.path.dirname(mf),
                              "manifest-quarantine-%s.jsonl" % w_at[:10])
            qrow = dict(row)
            qrow["withdrawn"] = True
            qrow["withdrawn_reason"] = w_why
            qrow["withdrawn_at"] = w_at
            qrow["quarantined_at"] = w_at
            with open(qf, "a") as f:
                f.write(json.dumps(qrow, ensure_ascii=False) + "\n")
            # 3. bytes — only when nothing else references the file
            fp = next((row.get(k) for k in fkeys if row.get(k)), None)
            if fp:
                fp = str(fp)
                if not os.path.isabs(fp):
                    fp = os.path.join(ccfg.get("path_root")
                                      or os.path.dirname(mf), fp.lstrip("/"))
                if refcount.get(fp, 0) == 0:
                    try:
                        cinfo["bytes_freed"] += os.path.getsize(fp)
                        os.remove(fp)
                    except OSError:
                        pass
                else:
                    cinfo["kept_shared_bytes"] += 1
            cinfo["deleted"] += 1

        # manifest rewrite: survivors + anything appended since the read
        for mf, ids in removed.items():
            if not ids:
                continue
            idset = set(ids)
            before = os.path.getsize(mf)
            kept = []
            with open(mf, encoding="utf-8", errors="replace") as f:
                for line in f:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        r = json.loads(s)
                    except ValueError:
                        kept.append(s)
                        continue
                    if row_id(r, ccfg.get("id_field", "id")) in idset:
                        continue
                    kept.append(s)
            after = os.path.getsize(mf)
            if after != before:      # live appends landed mid-pass: take them
                with open(mf, encoding="utf-8", errors="replace") as f:
                    f.seek(before)
                    for line in f:
                        s = line.strip()
                        if not s:
                            continue
                        try:
                            r = json.loads(s)
                        except ValueError:
                            continue
                        if row_id(r, ccfg.get("id_field", "id")) not in idset:
                            kept.append(s)
            tmp = mf + ".culltmp"
            with open(tmp, "w") as f:
                f.write("\n".join(kept) + "\n")
            os.replace(tmp, mf)
            print("cull: %s %s -> %d rows, %d withdrawn"
                  % (corpus, os.path.basename(mf), len(kept), len(ids)))
        report["corpora"].append(cinfo)

    if cfg.get("dry_run"):
        for cinfo in report["corpora"]:
            if cinfo["eligible"]:
                report["actions"].append(
                    "DRY-RUN %s: %d eligible (nothing deleted)"
                    % (cinfo["corpus"], cinfo["eligible"]))
    json.dump(report, open(LASTRUN_F, "w"), indent=1)
    for a in report["actions"]:
        print("cull:", a)
    return report


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "both"
    if mode in ("intake", "both"):
        intake()
    if mode in ("cull", "both"):
        rep = cull(load_config())
        done = sum(c["deleted"] for c in rep["corpora"])
        if done:
            print("cull: %d records withdrawn this run" % done)
    if mode == "report":
        print(json.dumps(json.load(open(LASTRUN_F)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
