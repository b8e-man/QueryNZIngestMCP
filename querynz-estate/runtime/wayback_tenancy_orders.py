#!/usr/bin/env python3
"""The wayback rescue QUEUE for the tenancy_tribunal surface.

The live order-PDF route (forms.justice.govt.nz/search/Documents/TTV2/PDF/*)
has refused the collector since 2026-11-18 — every read a failed read, logged.
The web archive holds copies of the same public addresses; this module drives
the runtime's existing rescue mechanism (`wayback_rescue.py`: the archive's own
CDX index, the `id_` raw bytes, one request per PAUSE_S) across the 504 order
addresses named in estate-lane-gaps@2026-11-25 section S3, SOONEST TAKE-DOWN
FIRST.

It is the queue the nightly rescue did not have: the nightly run enumerates
the archive and takes what it finds; this one is fed a named, ordered set, and
tracks per address whether the read landed, is retryable, or has no archive
copy at all. A run is RESUMABLE (state file, last event wins) and a failed
read is QUEUED, NEVER TERMINAL.

Order of a run:
  1. build the queue once from the ask (--build-queue): ask S3 orders -> the
     order's PDF address (the lane's own orders table, else the held listing
     landings), ordered by take_down then order_id.
  2. ask the archive's CDX index (ONE request) for the addresses it holds.
  3. walk the queue in order: an address the archive holds is fetched whole
     (`id_` bytes, snapshot time kept) and landed through the estate's own
     landing wrapper; an address the archive does not hold is recorded as an
     absent read and stays queued for a later run. Nothing is ever dropped.

Every failed / absent read is appended to gaps/tenancy_orders.jsonl
(source, url, reason, status, at). Response metadata and the listing context
ride a sidecar (sources/tenancy_tribunal/rescue_meta.jsonl), so the manifest
row itself stays exactly the lane's collector shape.

    python wayback_tenancy_orders.py --build-queue
    python wayback_tenancy_orders.py --budget-s 600 --max-requests 25
"""
import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

os.environ.setdefault("QV4_DOCS", "/opt/data/querynz-estate/store")
os.environ.setdefault("QV4_SOURCES", "/opt/data/querynz-estate/sources")

from support import db, jobrun                                    # noqa: E402
from support.docstore.landing import land, path_for               # noqa: E402
import wayback_rescue as wr                                       # noqa: E402  (the mechanism)

SOURCE = "tenancy_tribunal"
SURFACE = "tenancy_tribunal"
JOB = "qv4-tenancy-orders-rescue"
DOCS = "https://forms.justice.govt.nz/search/Documents/TTV2/"

ESTATE = "/opt/data/querynz-estate"
QUEUE = os.path.join(ESTATE, "tenancy_orders_rescue_queue.jsonl")
STATE = os.path.join(ESTATE, "tenancy_orders_rescue_state.jsonl")
GAPS = os.path.join(ESTATE, "gaps", "tenancy_orders.jsonl")
META = os.path.join(ESTATE, "sources", SOURCE, "rescue_meta.jsonl")
MANIFEST = os.path.join(ESTATE, "sources", SOURCE, "manifest.jsonl")
LANE_DB = os.path.join(ESTATE, "runtime", "db", "tenancy_tribunal.sqlite")
ASK = ("/opt/data/qnz-mcp/channel/bodies/"
       "efcdbdfba3e526fc2e7522b73919d948771c8f66d953f5e578f5b4c2748cc5ad")

PAUSE_S = wr.PAUSE_S                 # one request every 5s, the lane's floor
REFUSED = (403, 429, 503)            # a refused read stops a run (hard limit 6)
STOP_AFTER_FAILURES = 3


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _first(v):
    return v[0] if isinstance(v, list) and v else (None if isinstance(v, list) else v)


# ── the queue ────────────────────────────────────────────────────────────────

def _orders_table_map(order_ids):
    """{order_id: {source_url, unpublished_date, case_id, application_number}} from
    the lane's own orders table (the authoritative listed-order -> address map)."""
    out = {}
    if not os.path.exists(LANE_DB):
        return out
    con = sqlite3.connect(LANE_DB)
    con.row_factory = sqlite3.Row
    ids = list(dict.fromkeys(str(i) for i in order_ids))
    marks = ",".join("?" * len(ids))
    try:
        for r in con.execute(
                f"SELECT order_id, source_url, unpublished_date, case_id, application_number "
                f"FROM orders WHERE order_id IN ({marks})", ids):
            if r["source_url"]:
                out[str(r["order_id"])] = {k: r[k] for k in r.keys()}
    except sqlite3.Error:
        pass
    con.close()
    return out


def _listing_map(order_ids):
    """{order_id: {url, ...}} from the held listing JSON landings — fills the few
    orders the lane never enumerated (listed by the source, not yet in our table)."""
    want = {str(i) for i in order_ids}
    out = {}
    for fn in os.listdir(os.path.dirname(MANIFEST)):
        if not fn.endswith(".json"):
            continue
        try:
            d = json.load(open(os.path.join(os.path.dirname(MANIFEST), fn), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sha = fn[:-5]
        for doc in (d.get("response", {}).get("docs") or []):
            raw = doc.get("orderDetailJson_s") or []
            raw = raw if isinstance(raw, list) else [raw]
            try:
                orders = json.loads("[" + ",".join(raw) + "]") if raw else []
            except ValueError:
                continue
            mbie = str(_first(doc.get("tenancyMBIEOrder_txt")) or "").lower() == "yes"
            for o in orders:
                oid = str(o.get("orderId"))
                if oid not in want or oid in out:
                    continue
                if mbie and o.get("publishedOrderPdfName"):
                    url = DOCS + "PDF/" + urllib.parse.quote(o["publishedOrderPdfName"])
                else:
                    url = DOCS + urllib.parse.quote(oid) + ".pdf"
                out[oid] = {"url": url, "unpublished_date": _first(doc.get("unpublishedDate_s")),
                            "case_id": str(doc.get("id")), "application_number": str(_first(doc.get("applicationNumber_s")) or ""),
                            "listing_sha": sha}
                if len(out) >= len(want):
                    return out
    return out


def build_queue() -> dict:
    ask = json.load(open(ASK, encoding="utf-8"))
    orders = ask["sections"][2]["orders"]
    ids = [str(o["order_id"]) for o in orders]
    tmap = _orders_table_map(ids)
    lmap = _listing_map(ids)
    rows, unresolved = [], []
    for o in orders:
        oid, td = str(o["order_id"]), o["take_down"]
        m = tmap.get(oid) or lmap.get(oid)
        row = {"order_id": oid, "take_down": td,
               "url": (m or {}).get("source_url") or (m or {}).get("url"),
               "url_src": "orders_table" if oid in tmap else ("listing_landing" if oid in lmap else None),
               "case_id": (m or {}).get("case_id"),
               "application_number": (m or {}).get("application_number")}
        (rows if row["url"] else unresolved).append(row)
    rows.sort(key=lambda r: (r["take_down"], r["order_id"]))
    with open(QUEUE, "w", encoding="utf-8") as f:
        for i, r in enumerate(rows):
            r["seq"] = i
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"queued": len(rows), "unresolved": len(unresolved),
            "first": rows[0] if rows else None, "last": rows[-1] if rows else None}


def load_queue() -> list:
    out = []
    with open(QUEUE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def load_state() -> dict:
    """{order_id: last event} — resume: 'done' skips, anything else retries."""
    st = {}
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                st[e["order_id"]] = e
    return st


def append_state(**ev):
    ev.setdefault("at", now_iso())
    with open(STATE, "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def gap_row(url, reason, status, order_id, note=None):
    row = {"source": SOURCE, "url": url, "reason": reason, "status": status,
           "at": now_iso(), "order_id": str(order_id), "note": note}
    os.makedirs(os.path.dirname(GAPS), exist_ok=True)
    with open(GAPS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def meta_row(order, hdr, ref, path, snapshot):
    row = {"url": order["url"], "order_id": order["order_id"], "take_down": order["take_down"],
           "case_id": order.get("case_id"), "application_number": order.get("application_number"),
           "snapshot": snapshot, "snapshot_url": f"https://web.archive.org/web/{snapshot}id_/{order['url']}",
           "status": hdr.get("status"), "content_type": hdr.get("content_type"),
           "content_length": hdr.get("content_length"), "final_url": hdr.get("final_url"),
           "fetched_at": hdr.get("fetched_at"), "sha256": ref.sha256, "size": ref.size, "file": path,
           "landed_at": now_iso()}
    with open(META, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


# ── a run ────────────────────────────────────────────────────────────────────

def fetch_archive(url, snapshot):
    """The archived raw bytes of `url` at `snapshot` (`id_` = the original, never
    re-encoded). Returns (body, hdr, why); a refused read raises nothing here but
    is reported by `why` so the caller can stop."""
    snap = f"https://web.archive.org/web/{snapshot}id_/{url}"
    req = urllib.request.Request(snap, headers={"User-Agent": wr.UA})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            body = r.read()
            hdr = {"status": r.status, "final_url": r.geturl(),
                   "content_type": r.headers.get("Content-Type"),
                   "content_length": r.headers.get("Content-Length"),
                   "fetched_at": now_iso()}
        return body, hdr, ""
    except urllib.error.HTTPError as e:
        return None, {"status": e.code, "final_url": snap}, f"http:{e.code}"
    except Exception as e:                                    # noqa: BLE001
        return None, {"status": "transport", "final_url": snap}, f"transport:{type(e).__name__}"


def run(budget_s, max_requests, only_soonest=None):
    started = jobrun.now()
    t0 = time.monotonic()
    conn = db.connect(db.OWNER_KEY, "querynz_v4")
    try:
        conn._raw.execute("PRAGMA busy_timeout=30000")
    except Exception:                                          # noqa: BLE001
        pass

    queue = load_queue()
    if only_soonest:
        queue = queue[:only_soonest]
    state = load_state()
    out = {"queued": len(queue), "already_done": 0, "checked": 0, "landed": 0,
           "absent": 0, "failed": 0, "requests": 0, "stopped": "end",
           "landed_rows": [], "seconds": 0.0}

    # ONE request: the archive's own index for the whole surface (the mechanism's
    # pattern), so an absent address is known without a wasted fetch.
    try:
        cdx = wr.cdx_rows(wr.SURFACES[SURFACE][0][0], wr.SURFACES[SURFACE][0][1])
    except Exception as exc:                                   # noqa: BLE001
        cdx = {}
        out["stopped"] = f"cdx:{type(exc).__name__}"

    failures_in_row = 0
    for order in queue:
        st = state.get(order["order_id"])
        if st and st.get("state") == "done":
            out["already_done"] += 1
            continue
        out["checked"] += 1
        td, url = order["take_down"], order["url"]
        if not url:
            gap_row(url or "", "no-address", "unresolved", order["order_id"])
            out["absent"] += 1
            continue
        snapshot = cdx.get(url)
        if not snapshot:
            # the archive holds no copy of this address yet: an absent read,
            # queued for a later run, recorded once (retryable, never terminal).
            if not (st and st.get("reason") == "no-archive-snapshot"):
                gap_row(url, "no-archive-snapshot", "absent", order["order_id"],
                        note="the archive has no copy of this public address yet")
            append_state(order_id=order["order_id"], url=url, state="pending",
                         reason="no-archive-snapshot", status="absent")
            out["absent"] += 1
            continue
        if out["requests"] >= max_requests or time.monotonic() - t0 >= budget_s:
            out["stopped"] = "budget"
            break
        time.sleep(PAUSE_S if failures_in_row == 0 else wr.PAUSE_S)
        out["requests"] += 1
        body, hdr, why = fetch_archive(url, snapshot)
        if body is None:
            out["failed"] += 1
            failures_in_row += 1
            code = hdr.get("status")
            if isinstance(code, int) and code in REFUSED:
                gap_row(url, "refused", code, order["order_id"])
                append_state(order_id=order["order_id"], url=url, state="failed",
                             reason="refused", status=code)
                out["stopped"] = f"stopped: read refused ({code})"
                break
            gap_row(url, "error" if why.startswith("http") else "transport", code, order["order_id"])
            append_state(order_id=order["order_id"], url=url, state="failed",
                         reason=why, status=code)
            if failures_in_row >= STOP_AFTER_FAILURES:
                out["stopped"] = "stopped: failures in a row"
                break
            continue
        failures_in_row = 0
        if not body.startswith(b"%PDF"):
            gap_row(url, "not-a-pdf", hdr.get("status"), order["order_id"])
            append_state(order_id=order["order_id"], url=url, state="failed",
                         reason="not-a-pdf", status=hdr.get("status"))
            out["failed"] += 1
            continue
        # the snapshot time rides the record (the mechanism's provenance rule)
        fetched = dt.datetime.strptime(snapshot, "%Y%m%d%H%M%S").replace(
            tzinfo=dt.timezone.utc).isoformat()
        ref, new = land(body, name=url, source=SOURCE, conn=conn,
                        name_kind="url", fetched_at=fetched, content_type="application/pdf")
        snap = f"https://web.archive.org/web/{snapshot}id_/{url}"
        with conn.transaction():
            conn.execute("INSERT INTO docs.names (sha256, name, kind) VALUES (%s, %s, %s) "
                         "ON CONFLICT DO NOTHING", (ref.sha256, snap, "wayback"))
        meta_row(order, hdr, ref, path_for(ref.sha256), snapshot)
        append_state(order_id=order["order_id"], url=url, state="done",
                     reason="landed", status=200, sha256=ref.sha256, size=ref.size,
                     snapshot=snapshot, new=bool(new))
        out["landed"] += 1
        out["landed_rows"].append({"order_id": order["order_id"], "url": url,
                                   "sha256": ref.sha256, "size": ref.size,
                                   "snapshot": snapshot, "new": bool(new)})

    conn.close()
    out["seconds"] = round(time.monotonic() - t0, 1)
    detail = (f"tenancy-orders rescue: queued {out['queued']}, done-before {out['already_done']}, "
              f"landed {out['landed']}, absent {out['absent']}, failed {out['failed']}, "
              f"requests {out['requests']}; {out['stopped']}")
    print(json.dumps(out, ensure_ascii=False))
    print(detail)
    jobrun.record(JOB, not str(out["stopped"]).startswith("stopped:"), detail, started, out,
                  path=os.path.join(ESTATE, "runtime", "live", "logs", "tenancy-orders-rescue.log"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="wayback_tenancy_orders")
    ap.add_argument("--build-queue", action="store_true")
    ap.add_argument("--budget-s", type=float, default=600.0)
    ap.add_argument("--max-requests", type=int, default=25)
    ap.add_argument("--only-soonest", type=int, default=None)
    a = ap.parse_args(argv)
    if a.build_queue:
        print(json.dumps(build_queue(), ensure_ascii=False))
        return 0
    run(a.budget_s, a.max_requests, a.only_soonest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
