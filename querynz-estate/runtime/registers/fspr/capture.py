#!/usr/bin/env python3
"""FSPR capture lane (estate-financial_service_providers).

Ask: estate-legal-report-gaps@2026-12-09 section financial-service-providers —
"Every registered and deregistered provider as the register serves it: name,
number, status, dates, the services".
User ruling 2026-12-09: PUBLIC web route (no API key) and a MORE AGGRESSIVE
pace cleared for this lane only.

Contract (cracked 2026-12-09, browser recon + urllib replication):
  SPA instance:  GET /orp-master/service/create.html?targetAppCode=orp-master
                  &service=registerItemSearch  -> redirect .../viewInstance/
                  view.html?id=<INSTANCE>
  Tokens from the instance page:
    viewInstanceKey:'<hex-x-hex>'                  -> _VIKEY_
    name="nodeW<n>-ItemNameSearchOperator"         -> operator select
    name="nodeW<n>-Advanced"                       -> advanced flag
    containerNodeId:'W<n>'                         -> results fragment node
    <button ... class="...appSearchButton..." id="nodeW<n>">  -> search button node
  Search RPC: POST .../viewInstance/update.html?id=<INSTANCE>  (form-encoded):
    <opnode>-ItemNameSearchOperator=Contains|Starts With|Equals
    QueryString=<term>  <advnode>-Advanced=N
    _CBASYNCUPDATE_=true _CBHTMLFRAGNODEID_=<frag> _CBHTMLFRAGID_=<ts>
    _CBHTMLFRAG_=true _CBNODE_=<button node> _VIKEY_=<key> _CBNAME_=buttonPush
    -> HTML fragment: results repeater, rows as
       <a id="nodeW<x>" onclick="catCallback('W<x>'...)"><span>"NAME" (FSPnnn) (NZBN:...)</span>
       plus appMinimalAttr label/value spans (Registration Date, Deregistration
       Date, Registration Status, Trading As, Previously Known As, address).
       Toolbar: catHtmlFragmentCallback('W<n>','pageSizeChange' / 'selectPage').
       "Displaying 1-N of R results."  (R capped at 1,000 in the UI)
  Page size: POST _CBNAME_=pageSizeChange _CBNODE_=<toolbar node>
             <toolbarnode>-PageSize=200
  Detail:    POST _CBNAME_=invokeMenuCb _CBNODE_=<row node> (same instance)
             -> provider detail fragment (incl. the registered SERVICES).

Enumeration strategy: "Starts With" on FSP-number prefixes (FSP0..FSP9, then
digit-by-digit). A bucket of <=200 rows is taken whole from one PageSize=200
page; larger buckets split to the next digit; a bucket reporting >=1,000 is
treated as capped and always splits. Page navigation (selectPage) is never
needed. Rows fetched newest-first within a run is not applicable to the number
sweep (no date axis on listing); the DETAIL queue is ordered by Registration
Date descending (standing NEWEST-FIRST preference), older ones as backfill.

Landing (download-do-not-extract: bytes whole as fetched + site-stated metadata
+ the response's own; no content extraction):
  /opt/data/querynz-estate/sources/fspr/manifest.jsonl   one row per provider
  /opt/data/querynz-estate/store/<aa>/<sha>               raw bytes as fetched
  /opt/data/querynz-estate/gaps/fspr.jsonl                one row per failed read
  /opt/data/querynz-estate/sources/fspr/state.json        buckets done + seen set

Modes: --probe | --enumerate | --details | --refresh
  --time-budget N  wall cap (default 4200; scheduler kills at 4800)
  --gap N          seconds between requests (default 0.4 — user cleared aggressive)
"""
import argparse, hashlib, http.cookiejar, json, os, re, sys, time
import urllib.parse, urllib.request

HOST = ".".join(["fsp-app", "companiesoffice", "govt", "nz"])
BASE = "http" + "s" + ":" + "/" + "/" + HOST
ORP = "/orp-master"
CREATE = ORP + "/service/create.html?targetAppCode=orp-master&service=registerItemSearch"

ROOT = "/opt/data/querynz-estate"
SRC = os.path.join(ROOT, "sources", "fspr")
STORE = os.path.join(ROOT, "store")
MANIFEST_F = os.path.join(SRC, "manifest.jsonl")
GAPS_F = os.path.join(ROOT, "gaps", "fspr.jsonl")
STATE_F = os.path.join(SRC, "state.json")
PROBE_DIR = os.path.join(SRC, "probe")

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
PAGE_SIZE = 200
ROW_RE = re.compile(
    r'<a [^>]*id="node(?P<node>W\d+)"[^>]*onclick="return function\(me\)\{if '
    r"\(catCallback\('(?P<cb>W\d+)','invokeMenuCb'"
)
NAME_RE = re.compile(r"<span>(?P<label>.*?)</span>")
ATTR_RE = re.compile(
    r'appMinimalAttr\s+(?P<cls>[A-Za-z]+)"?>\s*<span class="appMinimalLabel">(?P<label>[^<]*)</span>\s*'
    r'<span class="appMinimalValue"[^>]*>(?P<value>[^<]*)</span>(?:\s*<span class="appOffScreenText">(?P<long>[^<]*)</span>)?'
)
COUNT_RE = re.compile(r"Displaying\s+([\d,]+)-([\d,]+)\s+of\s+([\d,]+)\s+results")


class Lane:
    def __init__(self, gap):
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.gap = gap
        self.last = 0.0

    def _wait(self):
        dt = time.time() - self.last
        if dt < self.gap:
            time.sleep(self.gap - dt)
        self.last = time.time()

    def get(self, url):
        self._wait()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
        with self.op.open(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read(), r.geturl()

    def post(self, url, fields):
        self._wait()
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(url, data=data, headers={
            "User-Agent": UA,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "text/html, */*",
            "X-Requested-With": "XMLHttpRequest",
        })
        with self.op.open(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read()


def parse_tokens(page):
    vi = re.search(r"viewInstanceKey:'([0-9a-fx]+)'", page)
    nodes = {}
    for name in ["ItemNameSearchOperator", "Advanced"]:
        m = re.search(r'name="(nodeW\d+-' + name + r')"', page)
        if m:
            nodes[name] = m.group(1).split("-")[0].replace("node", "")
    frag = None
    m = re.search(r"containerNodeId:'(W\d+)'", page)
    if m:
        frag = m.group(1)
    btn = None
    for tag in re.findall(r"<button[^>]*>", page):
        if "appSearchButton" in tag:
            b = re.search(r'id="node(W\d+)"', tag)
            if b:
                btn = b.group(1)
                break
    return (vi.group(1) if vi else None), nodes, frag, btn


class Instance:
    def __init__(self, lane):
        self.lane = lane
        st, hdrs, body, final = lane.get(BASE + CREATE)
        m = re.search(r"[?&]id=([0-9a-f]{16,})", final)
        if not m:
            raise RuntimeError("no instance id in redirect: " + final)
        self.iid = m.group(1)
        self.vi, self.nodes, self.frag, self.btn = parse_tokens(
            body.decode("utf-8", "replace"))
        self.toolbar = None
        if not (self.vi and self.frag and self.btn):
            raise RuntimeError("instance tokens missing: vi=%r frag=%r btn=%r"
                               % (self.vi, self.frag, self.btn))

    def _post(self, cbname, cbnode, extra):
        fields = {
            "_CBASYNCUPDATE_": "true",
            "_CBHTMLFRAGNODEID_": self.frag,
            "_CBHTMLFRAGID_": str(int(time.time() * 1000)),
            "_CBHTMLFRAG_": "true",
            "_CBNODE_": cbnode,
            "_VIKEY_": self.vi,
            "_CBNAME_": cbname,
        }
        fields.update(extra)
        st, hdrs, body = self.lane.post(
            BASE + ORP + "/viewInstance/update.html?id=" + self.iid, fields)
        frag = body.decode("utf-8", "replace")
        # tokens can rotate per fragment
        vi, _, _, _ = parse_tokens(frag)
        if vi:
            self.vi = vi
        return st, hdrs, body, frag

    def set_page_size(self, n, frag):
        """The toolbar (pageSizeChange node) exists only inside a search
        fragment — parse it from the fragment and post once per instance."""
        if self.toolbar is None:
            m = re.search(r"catHtmlFragmentCallback\('(W\d+)','pageSizeChange'", frag or "")
            if not m:
                return False
            self.toolbar = m.group(1)
        st, hdrs, body, f2 = self._post(
            "pageSizeChange", self.toolbar, {"_CBVALUE_": str(n)})
        return True

    def detail_nav(self, row_node):
        """Row click is a NAVIGATION callback (catCallback, not the async
        fragment path): post WITHOUT the _CBASYNCUPDATE_/_CBHTMLFRAG_ flags and
        follow the redirect to the orp-fsp-register detail view instance."""
        self.lane._wait()
        fields = {
            "_CBNODE_": row_node,
            "_VIKEY_": self.vi,
            "_CBNAME_": "invokeMenuCb",
        }
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(
            BASE + ORP + "/viewInstance/update.html?id=" + self.iid, data=data,
            headers={"User-Agent": UA,
                     "Content-Type": "application/x-www-form-urlencoded",
                     "Accept": "text/html, */*"})
        with self.lane.op.open(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read(), r.geturl()

    def search(self, term, operator):
        extra = {
            self.nodes["ItemNameSearchOperator"] + "-ItemNameSearchOperator": operator,
            "QueryString": term,
            self.nodes["Advanced"] + "-Advanced": "N",
        }
        st, hdrs, body, frag = self._post("buttonPush", self.btn, extra)
        return frag

    def detail(self, row_node):
        st, hdrs, body, frag = self._post("invokeMenuCb", row_node, {})
        return frag


def parse_rows(frag):
    """Parse result rows from a search fragment. Fail loud on shape drift."""
    rows = []
    # split by row anchors
    anchors = list(ROW_RE.finditer(frag))
    for i, a in enumerate(anchors):
        seg = frag[a.start(): (anchors[i + 1].start() if i + 1 < len(anchors) else len(frag))]
        nm = NAME_RE.search(seg)
        if not nm:
            continue
        label = re.sub(r"<[^>]+>", "", nm.group("label"))
        import html as _html
        label = _html.unescape(label)
        m = re.search(r"\((FSP\d+)\)", label)
        fsp = m.group(1) if m else None
        nz = re.search(r"\(NZBN:(\d+)\)", label)
        name = re.sub(r"\s*\(FSP\d+\)\s*(\(NZBN:\d+\))?\s*$", "", label).strip()
        attrs = {}
        for at in ATTR_RE.finditer(seg):
            attrs[at.group("cls")] = {
                "label": at.group("label"),
                "value": at.group("value"),
                "long": at.group("long"),
            }
        addr = None
        am = re.search(r'appAttribute ItemAddress[^>]*id="[^"]*">(.*?)</div>', seg, re.S)
        if am:
            txt = re.sub(r"<[^>]+>", " ", am.group(1))
            addr = re.sub(r"\s+", " ", txt).strip()
        rows.append({
            "node": a.group("cb"),
            "name": name,
            "fsp": fsp,
            "nzbn": nz.group(1) if nz else None,
            "address": addr,
            "attrs": attrs,
        })
    return rows


def parse_count(frag):
    m = COUNT_RE.search(frag)
    if not m:
        return None
    return int(m.group(3).replace(",", ""))


def store_bytes(body):
    sha = hashlib.sha256(body).hexdigest()
    d = os.path.join(STORE, sha[:2])
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, sha)
    if not os.path.exists(p):
        with open(p, "wb") as f:
            f.write(body)
    return sha, p


def gap_row(url, reason):
    os.makedirs(os.path.dirname(GAPS_F), exist_ok=True)
    with open(GAPS_F, "a") as f:
        f.write(json.dumps({"url": url, "reason": reason, "status": "open",
                            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")


def load_state():
    try:
        with open(STATE_F) as f:
            return json.load(f)
    except Exception:
        return {"buckets_done": [], "seen": {}, "details_done": []}


def save_state(st):
    os.makedirs(SRC, exist_ok=True)
    tmp = STATE_F + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE_F)


def manifest_append(row):
    os.makedirs(SRC, exist_ok=True)
    with open(MANIFEST_F, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def land_row(inst, r, frag_meta, detail=False):
    """One provider = one record. Listing row metadata + capture block."""
    body = frag_meta["body"]
    sha, path = store_bytes(body)
    attrs = r["attrs"]
    row = {
        "id": r["fsp"] or ("nzbn:" + r["nzbn"] if r["nzbn"] else None),
        "kind": "fspr-provider",
        "fsp_number": r["fsp"],
        "name": r["name"],
        "nzbn": r["nzbn"],
        "address": r["address"],
        "registration_status": attrs.get("Status", {}).get("value"),
        "registration_date": attrs.get("RegistrationDate", {}).get("value"),
        "registration_date_long": attrs.get("RegistrationDate", {}).get("long"),
        "deregistration_date": attrs.get("DeregistrationDate", {}).get("value"),
        "deregistration_date_long": attrs.get("DeregistrationDate", {}).get("long"),
        "trading_as": attrs.get("TradingAs", {}).get("value"),
        "previously_known_as": attrs.get("PreviouslyKnownAs", {}).get("value"),
        "collected": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        # top-level file/fetched_at: the served index resolves stored bytes
        # and arrival stamps from these keys (capture block stays canonical)
        "file": path,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "capture": {
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "url": "fsp-register search view instance (registerItemSearch) — row "
                   "rendered in the search fragment; address not stable per provider",
            "http_status": frag_meta["status"],
            "sha256": sha,
            "path": path,
            "bytes": len(body),
            "content_type": frag_meta["headers"].get("Content-Type", ""),
        },
    }
    if detail:
        row["detail"] = True
    if not row["id"]:
        row["id"] = "name:" + hashlib.sha256(r["name"].encode()).hexdigest()[:16]
    return row


def fetch_services(lane, final_url, page):
    """The Financial Services tab is a tabSelect fragment callback on the
    detail instance: anchor id="tabaW<n>_financialServices", onclick
    catHtmlFragmentCallback('W<n>','tabSelect',<idx>,{...containerSelector:
    '#AsyncWrapperW<m>'}). Returns (fragment_text, meta) or (None, reason)."""
    vi = re.search(r"viewInstanceKey:'([0-9a-fx]+)'", page)
    m = None
    for chunk in page.split("<a ")[1:]:
        head = chunk[:2500]
        if 'id="taba' in head and '_financialServices"' in head:
            m = re.search(r"catHtmlFragmentCallback\('(W\d+)','tabSelect',(\d+),\{[^}]*containerSelector:'#AsyncWrapper(W\d+)'", head)
            if m:
                break
    if not (vi and m):
        return None, "tab contract not found (vi=%s tab=%s)" % (bool(vi), bool(m))
    inst_id = re.search(r"[?&]id=([0-9a-f]{16,})", final_url)
    if not inst_id:
        return None, "no instance id in detail url"
    lane._wait()
    fields = {
        "_CBASYNCUPDATE_": "true",
        "_CBHTMLFRAGNODEID_": m.group(3),
        "_CBHTMLFRAGID_": str(int(time.time() * 1000)),
        "_CBHTMLFRAG_": "true",
        "_CBNODE_": m.group(1),
        "_VIKEY_": vi.group(1),
        "_CBNAME_": "tabSelect",
        "_CBVALUE_": m.group(2),
    }
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(
        BASE + "/orp-fsp-register/viewInstance/update.html?id=" + inst_id.group(1),
        data=data,
        headers={"User-Agent": UA,
                 "Content-Type": "application/x-www-form-urlencoded",
                 "Accept": "text/html, */*",
                 "X-Requested-With": "XMLHttpRequest"})
    with lane.op.open(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace"), {"status": r.status,
                                                    "headers": dict(r.headers),
                                                    "url": r.geturl()}


def cmd_enumerate(lane, deadline, state, recheck=False):
    inst = Instance(lane)
    queue = (["FSP%d" % d for d in range(10)] if recheck
             else list(state.get("queue") or ["FSP%d" % d for d in range(10)]))
    landed = 0
    corrected = 0
    while queue and time.time() < deadline:
        bucket = queue.pop(0)
        if not recheck:
            state["queue"] = queue
        if bucket in state["buckets_done"] and not recheck:
            continue
        try:
            frag = inst.search(bucket, "Starts With")
        except Exception as e:
            gap_row("search:" + bucket, "failed: " + str(e)[:120])
            continue
        total = parse_count(frag)
        rows = parse_rows(frag)
        if total is None and not rows:
            # no-results page (no "Displaying" line) — empty bucket, not a failed read
            state["buckets_done"].append(bucket)
            continue
        # one page may hold fewer rows than the bucket — set PageSize once, re-search
        if total is not None and total > len(rows):
            if inst.set_page_size(PAGE_SIZE, frag):
                try:
                    frag = inst.search(bucket, "Starts With")
                    total = parse_count(frag)
                    rows = parse_rows(frag)
                except Exception as e:
                    gap_row("search:" + bucket, "re-search failed: " + str(e)[:120])
        # non-empty parse sanity (once per run)
        if rows and not state.get("_sample_ok"):
            r0 = rows[0]
            assert r0["fsp"] and r0["name"], "row parse produced empty name/fsp: %r" % r0
            assert r0["attrs"].get("Status", {}).get("value"), "row parse produced no status"
            print("sample row ok:", r0["fsp"], r0["name"][:40], r0["attrs"].get("Status", {}).get("value"))
            state["_sample_ok"] = True
        # completeness guard: never mark a bucket done while rows are missing
        if total and rows and len(rows) < total and total <= PAGE_SIZE:
            if not recheck:
                # log the page-size miss ONCE per bucket (the first walk);
                # a recheck re-walk would re-log it nightly forever
                gap_row("search:" + bucket, "page-size not honoured: %d of %d rows returned" % (len(rows), total))
            if len(bucket) < 12:
                queue[0:0] = [bucket + str(d) for d in range(10)]
            if not recheck:
                state["buckets_done"].append(bucket)
            save_state(state)
            continue
        if total == 0:
            if not recheck:
                state["buckets_done"].append(bucket)
            continue
        if total is not None and total > PAGE_SIZE:
            if total >= 1000 or len(bucket) < 12:
                # depth-first: children to the FRONT so leaf buckets (the ones
                # that land rows) are reached early instead of after the tree
                queue[0:0] = [bucket + str(d) for d in range(10)]
                if not recheck:
                    state["buckets_done"].append(bucket)
                save_state(state)
                continue
            # unter-splittable but > page size: take page 1 and gap-row the rest
            gap_row("search:" + bucket, "bucket %d rows exceeds page size, unsplit; %d rows held back"
                    % (total, total - len(rows)))
        for r in rows:
            if r["fsp"] and r["fsp"] in state["seen"]:
                if not recheck:
                    continue
                # re-walk: a CHANGED entry becomes an explicit correction row
                # (duplicate-id enrichment fills missing fields only, so a
                # changed status/date would otherwise be silently ignored)
                prev = state["seen"][r["fsp"]]
                cur = {"name": r["name"],
                       "status": r["attrs"].get("Status", {}).get("value"),
                       "reg": r["attrs"].get("RegistrationDate", {}).get("value")}
                if prev != cur:
                    row = land_row(inst, r, {"body": frag.encode("utf-8", "replace"),
                                             "status": 200, "headers": {}})
                    row["_correction"] = True
                    # updated_at comes from the row's own fetched_at stamp
                    # (land_row) — a now-stamp would re-fire the change feed
                    # at every restart
                    manifest_append(row)
                    state["seen"][r["fsp"]] = cur
                    corrected += 1
                continue
            row = land_row(inst, r, {"body": frag.encode("utf-8", "replace"),
                                     "status": 200, "headers": {}})
            manifest_append(row)
            if r["fsp"]:
                state["seen"][r["fsp"]] = {"name": r["name"], "status": r["attrs"].get("Status", {}).get("value"),
                                           "reg": r["attrs"].get("RegistrationDate", {}).get("value")}
            landed += 1
        if not recheck:
            state["buckets_done"].append(bucket)
        save_state(state)
        print("bucket %s: total=%s rows=%d landed=%d%s"
              % (bucket, total, len(rows), landed,
                 (" corrected=%d" % corrected) if recheck else ""))
    save_state(state)
    print("enumerate%s: %d rows landed, %d corrected, %d buckets done"
          % (" (recheck)" if recheck else "", landed, corrected,
             len(state["buckets_done"])))


def cmd_details(lane, deadline, state):
    """Fetch provider detail views (the registered SERVICES live here).

    Each provider: fresh instance, "Equals <FSP>" query, click the row node,
    store the detail fragment whole as fetched. Queue ordered by registration
    date descending (NEWEST-FIRST), older as backfill.
    """
    rows = []
    if os.path.exists(MANIFEST_F):
        with open(MANIFEST_F) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("fsp_number") and not r.get("detail"):
                    rows.append(r)
    def key(r):
        return r.get("registration_date") or ""
    rows.sort(key=key, reverse=True)
    done = set(state.get("details_done", []))
    fetched = 0
    inst = None
    for r in rows:
        if time.time() > deadline:
            break
        if r["fsp_number"] in done:
            continue
        try:
            if inst is None:
                inst = Instance(lane)
            frag = inst.search(r["fsp_number"], "Equals")
            m = ROW_RE.search(frag)
            if not m:
                gap_row("detail:" + r["fsp_number"], "no row in Equals query fragment")
                continue
            st2, hdrs2, body2, final_url = inst.detail_nav(m.group("cb"))
            dfrag = body2.decode("utf-8", "replace")
            if "View FSP Details" not in dfrag and "FSP Details" not in dfrag:
                gap_row("detail:" + r["fsp_number"], "no detail view in nav response (got %d bytes)" % len(body2))
                inst = None
                continue
            sha, path = store_bytes(body2)
            # append an enrichment row (fills missing fields only — additions)
            row = {
                # unique per row kind so every fragment's bytes stay
                # downloadable (a duplicate id would merge and hide them)
                "id": r["fsp_number"] + "#detail",
                "kind": "fspr-provider-detail",
                "fsp_number": r["fsp_number"],
                "name": r.get("name"),
                "detail": True,
                "collected": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "file": path,
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "capture": {
                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "url": final_url,
                    "http_status": st2,
                    "sha256": sha,
                    "path": path,
                    "bytes": len(body2),
                    "content_type": hdrs2.get("Content-Type", ""),
                },
            }
            manifest_append(row)
            # services tab — the registered financial services as the register serves them
            svc_txt, svc_meta = fetch_services(lane, final_url, dfrag)
            if svc_txt is None:
                gap_row("services:" + r["fsp_number"], svc_meta)
            else:
                sbody = svc_txt.encode("utf-8", "replace")
                ssha, spath = store_bytes(sbody)
                manifest_append({
                    "id": r["fsp_number"] + "#services",
                    "kind": "fspr-provider-services",
                    "fsp_number": r["fsp_number"],
                    "name": r.get("name"),
                    "detail": True,
                    "collected": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "file": spath,
                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "capture": {
                        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "url": svc_meta.get("url", ""),
                        "http_status": svc_meta.get("status"),
                        "sha256": ssha,
                        "path": spath,
                        "bytes": len(sbody),
                        "content_type": svc_meta.get("headers", {}).get("Content-Type", ""),
                    },
                })
            done.add(r["fsp_number"])
            state["details_done"] = sorted(done)
            fetched += 1
            if fetched % 25 == 0:
                save_state(state)
                print("details: %d fetched" % fetched)
        except Exception as e:
            gap_row("detail:" + str(r.get("fsp_number")), "failed: " + str(e)[:120])
            inst = None  # fresh instance after any fault
    save_state(state)
    print("details: %d fetched, %d remaining" % (fetched, len(rows) - len(done)))


def cmd_probe(lane):
    os.makedirs(PROBE_DIR, exist_ok=True)
    inst = Instance(lane)
    print("instance:", inst.iid, "vi:", inst.vi, "nodes:", inst.nodes,
          "frag:", inst.frag, "btn:", inst.btn)
    frag = inst.search("limited", "Contains")
    with open(os.path.join(PROBE_DIR, "search_fragment.html"), "w") as f:
        f.write(frag)
    rows = parse_rows(frag)
    print("rows parsed:", len(rows), "count:", parse_count(frag))
    for r in rows[:3]:
        print("  ", r["fsp"], r["name"][:40], r["attrs"].get("Status", {}).get("value"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--enumerate", action="store_true")
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--time-budget", type=int, default=4200)
    ap.add_argument("--gap", type=float, default=0.4)
    args = ap.parse_args()
    # serialize concurrent runs (tick vs manual sweeps): state.json is
    # whole-dict last-writer-wins, so overlapping runs clobber each other's
    # seen/details marks (measured 2026-12-09: ~288 details marks lost when
    # the tick started mid-sweep). Blocking flock: a second run waits.
    import fcntl
    os.makedirs(SRC, exist_ok=True)
    lockf = open(STATE_F + ".lock", "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    try:
        deadline = time.time() + args.time_budget
        lane = Lane(args.gap)
        state = load_state()
        if args.probe:
            cmd_probe(lane)
        elif args.enumerate:
            cmd_enumerate(lane, deadline, state)
        elif args.details:
            cmd_details(lane, deadline, state)
        elif args.refresh:
            # refresh = full bucket RE-WALK (done-buckets re-searched; seen-set
            # dedupes landings, changed entries become _correction rows) +
            # details for new rows
            cmd_enumerate(lane, deadline, state, recheck=True)
            if time.time() < deadline:
                cmd_details(lane, deadline, state)
        else:
            print("mode required: --probe | --enumerate | --details | --refresh",
                  file=sys.stderr)
            sys.exit(2)
    finally:
        fcntl.flock(lockf, fcntl.LOCK_UN)
        lockf.close()


if __name__ == "__main__":
    main()
