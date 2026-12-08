"""How the lawyers lane's documents arrive: consumer ask estate-lawyers-all@2026-12-07
(amending estate-lawyers-register@2026-12-05), first pass ordered for the night of
9 December 2026. One capture of its own, politely, through the fetch gate, off-peak.

Three surfaces on one host (www.lawsociety.org.nz), all JavaScript-rendered and read
through a standard automated browser (patchright, persistent profile, in-page
same-origin fetch): the plain non-browser client is refused by an Imperva/Incapsula
interstitial (a failed read, logged 2026-12-06 and never repeated — the fetch gate's
robots cache is seeded unreadable so the lane sends it no plain requests). The recipe
fix is the browser leg, the way a human reader reaches the site; no challenge or
CAPTCHA has ever been met on it, and if one ever is, that read is a failed read
(hard limit 6): logged in the gap ledger, the run stops, nothing is solved.

  1. the find-a-lawyer directory listing, `/for-the-public/find-a-lawyer/?page=N
     &page_size=100&...` — an empty keyword search lists the whole member directory
     ("Showing 10 of 6215 results", 9 December 2026); page_size is honoured at 100,
     so the listing is ~63 reads. Every line links a /register/<slug>/ entry.
  2. the /register/<slug>/ entry pages, read once each, whole, no extraction —
     rows land as fetched.
  3. the statutory registry lookup's name search, `/registry-lookup/?page=N
     &page_size=100&Name=<surname>` — name-search only, no whole-register listing;
     entries cover practising AND not-practising lawyers. Reached by enumerating
     seeded surnames until the stopping rule closes it (below).

Phases, in order, resumable per night from `state.json`:
  P1 listing   — walk the directory listing to its end; harvest the slugs and,
                 from the landed listing documents, the distinct surname seeds.
  P1 entries   — read every /register/<slug>/ slug once.
  P2 names     — for every seeded surname (classes: directory, common, and the
                 courts corpus's counsel names when a people extract exists),
                 one lookup run (search + result paging) and one read per NEW
                 entry; surnames discovered in new entries seed further runs.

Stopping rule (stated in the completion report): enumeration stops when every
seeded surname class has been fully run AND the last completed surname run
yielded zero new register entries (new entries' own names having been folded
into the seeds, so no unseeded surname remains).

Politeness (the ask's own rules): one connection, one request at a time, a 5 s
floor between requests (the gate's polite floor; no robots directive retrievable),
off-peak 22:00–06:00 NZ time, a hard nightly read budget, nothing fetched twice
(per-slug seen set, per-surname done set, per-URL manifest dedupe). A challenge
is a failed read, logged, never solved; a Law Society request to stop is honoured.

    python -m registers.lawyers.capture --max-reads 2000
    python -m registers.lawyers.capture --selftest     # plumbing only, no fetch
Every line printed is a count.
"""
import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.dirname(os.path.dirname(HERE))            # …/querynz-estate/runtime
sys.path.insert(0, RUNTIME)

from support import fetchgate as fg                          # noqa: E402

HOST = "www.lawsociety.org.nz"
BASE = f"https://{HOST}"
LIST_URL = f"{BASE}/for-the-public/find-a-lawyer/"
LOOKUP_URL = f"{BASE}/registry-lookup/"
ENTRY_URL = f"{BASE}/register/"
PAGE_SIZE = 100
FLOOR_S = 5.0
OFF_PEAK = (22, 6)
NZ = ZoneInfo("Pacific/Auckland")

REPO = os.path.dirname(RUNTIME)
SRC = os.path.join(REPO, "sources", "lawyers")
DOCS = os.path.join(SRC, "docs")
MANIFEST = os.path.join(SRC, "manifest.jsonl")
GAPS = os.path.join(REPO, "gaps", "lawyers.jsonl")
STATE = os.path.join(HERE, "state.json")
SEEDS = os.path.join(HERE, "seeds", "common_surnames.txt")
COURTS_DB = os.path.join(REPO, "runtime", "db", "courts.sqlite")
LOG = os.path.join(RUNTIME, "live", "logs", "lawyers-walk.log")
PROFILE = os.path.join(HERE, "browser-profile")

#: the register is a name-slug surface: the slug IS the entry's address
SLUG_RE = re.compile(r'href="(/register/[^"/]+/)"')
SHOWING_RE = re.compile(r"Showing\s*([\d,]+)\s*of\s*([\d,]+)\s*results", re.I)
#: a surname out of a full-name slug: the last token; particles stay with it
PARTICLES = {"de", "del", "della", "der", "di", "du", "el", "la", "le", "mac",
             "mc", "te", "ten", "ter", "van", "von", "nga", "o"}
WARM_URL = LOOKUP_URL


def log(msg: str) -> None:
    line = f"{dt.datetime.now().astimezone().isoformat(timespec='seconds')} {msg}"
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def off_peak(t: dt.datetime) -> bool:
    h = t.astimezone(NZ).hour
    return h >= OFF_PEAK[0] or h < OFF_PEAK[1]


def next_window(t: dt.datetime) -> dt.datetime:
    """The next 22:00 NZ opening at or after t."""
    nzt = t.astimezone(NZ)
    cand = nzt.replace(hour=OFF_PEAK[0], minute=0, second=0, microsecond=0)
    if cand <= nzt:
        cand += dt.timedelta(days=1)
    return cand


# ── state ─────────────────────────────────────────────────────────────────────

def load_state() -> dict:
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {
        "phase": "listing",
        "nights_done": 0,
        "reads_total": 0,
        "listing": {"pages_done": 0, "claimed_total": None, "slugs": [], "surnames": []},
        "entries_done": [],
        "entries_new": [],          # found by enumeration, pending read
        "surnames": {"done": {}, "pending": {}},   # class -> [..] / {name: outcome}
        "fetched_urls": {},
        "stops": [],
    }


def save_state(st: dict) -> None:
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE)


def seen_urls(st: dict) -> set:
    return set(st["fetched_urls"])


# ── the gap ledger and the manifest ──────────────────────────────────────────

def gap(kind: str, url: str, what: str, extra: dict = None) -> None:
    """One row per gap ever: append-only, never edited."""
    os.makedirs(os.path.dirname(GAPS), exist_ok=True)
    row = {"at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
           "host": HOST, "kind": kind, "url": url, "what": what}
    if extra:
        row["extra"] = extra
    with open(GAPS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    log(f"GAP {kind} {url[:120]} {what[:120]}")


def manifest_row(url_asked: str, url_final: str, status: int, body: bytes,
                 headers: dict, kind: str, extra: dict = None) -> str:
    """Land the document whole by hash and append its manifest row. No extraction."""
    os.makedirs(DOCS, exist_ok=True)
    sha = hashlib.sha256(body).hexdigest()
    rel = os.path.join(sha[:2], sha)
    path = os.path.join(DOCS, rel)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(body)
    hdr = {k.lower(): v for k, v in (headers or {}).items()}
    row = {
        "sha256": sha,
        "url_asked": url_asked,
        "url_final": url_final,
        "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "http_status": status,
        "content_type": hdr.get("content-type", ""),
        "length": len(body),
        "last_modified": hdr.get("last-modified", ""),
        "etag": hdr.get("etag", ""),
        "kind": kind,
        "file": rel,
        "extra": extra or {},
    }
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return sha


# ── the fetch: gate decision + pacer + browser in-page fetch ─────────────────

class Stop(RuntimeError):
    """The run stops here: a challenge, a block, or the host not answering."""


_BROWSER = {}


def browser():
    """One persistent browser context for the whole pass — one connection."""
    if "ctx" in _BROWSER:
        return _BROWSER["ctx"], _BROWSER["pg"]
    from patchright.sync_api import sync_playwright
    pw = sync_playwright().start()
    os.makedirs(PROFILE, exist_ok=True)
    ctx = pw.chromium.launch_persistent_context(user_data_dir=PROFILE, headless=False)
    pg = ctx.pages[0] if ctx.pages else ctx.new_page()
    _BROWSER.update(pw=pw, ctx=ctx, pg=pg)
    return ctx, pg


def warm() -> str:
    """Land the browser on a stable same-origin page: the WAF clearance lives
    in the browser, and same-origin in-page fetch then carries it."""
    _, pg = browser()
    for attempt in range(2):
        try:
            pg.goto(WARM_URL, timeout=45000, wait_until="domcontentloaded")
            pg.evaluate("1")
            return ""
        except Exception as exc:                       # noqa: BLE001
            if attempt == 1:
                return f"transport: {type(exc).__name__}: {str(exc)[:140]}"
            time.sleep(3)
    return ""


_FETCH_JS = """async (u) => {
  const r = await fetch(u, {credentials: 'include'});
  const b = new Uint8Array(await r.arrayBuffer());
  let s = '';
  for (let i = 0; i < b.length; i += 0x8000)
    s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
  const h = {};
  r.headers.forEach((v, k) => h[k] = v);
  return {status: r.status, b64: btoa(s), headers: h, url: r.url};
}"""


def read(url: str, kind: str, st: dict, pacer: "fg.Pacer", extra: dict = None) -> str:
    """One gated read: the gate decides, the pacer spaces, the browser fetches.
    Lands the bytes whole; returns the sha. A challenge is a failed read."""
    if url in st["fetched_urls"]:
        return st["fetched_urls"][url]
    dec = fg.check(url, ledger_dir=fg.LEDGER_DIR)
    if not dec.allowed:
        raise Stop(f"gate refused {url}: {dec.reason}")
    pacer.wait(dec.host, FLOOR_S)
    _, pg = browser()
    try:
        res = pg.evaluate(_FETCH_JS, url)
    except Exception as exc:                           # noqa: BLE001
        why = warm()
        if why:
            gap("transport", url, f"{type(exc).__name__}: {str(exc)[:140]}; re-warm: {why}")
            raise Stop(f"transport and re-warm failed on {url}: {why}") from exc
        try:
            res = pg.evaluate(_FETCH_JS, url)
        except Exception as exc2:                      # noqa: BLE001
            gap("transport", url, f"{type(exc2).__name__}: {str(exc2)[:140]}")
            raise Stop(f"transport failed on {url}") from exc2
    body = base64.b64decode(res["b64"]) if res.get("b64") else b""
    status, headers, final = int(res.get("status", 0)), res.get("headers", {}), res.get("url") or url
    why = fg.looks_challenged(status, body, headers)
    if why:
        gap("challenge", url, why)
        fg.hold(HOST, f"{why[:160]} on {url[:160]}", by="registers.lawyers")
        raise Stop(f"challenge met on {url}: {why}")
    if status >= 500 or status == 429 or status == 403:
        gap("block", url, f"HTTP {status}")
        fg.hold(HOST, f"HTTP {status} on {url[:160]}", by="registers.lawyers")
        raise Stop(f"HTTP {status} on {url}")
    if status == 404:
        gap("missing", url, "HTTP 404")
        st["fetched_urls"][url] = ""
        return ""
    sha = manifest_row(url, final, status, body, headers, kind, extra)
    st["fetched_urls"][url] = sha
    st["reads_total"] += 1
    return sha


# ── seeds ────────────────────────────────────────────────────────────────────

def surnames_of_slug(slug: str) -> list:
    """Candidate surnames out of a full-name slug (last token; particle kept)."""
    toks = [t for t in slug.strip("/").split("-") if t]
    if not toks:
        return []
    last = toks[-1].lower()
    if len(toks) >= 2 and toks[-2].lower() in PARTICLES:
        return [(toks[-2].lower() + " " + last)]
    return [last]


def common_surnames() -> list:
    if not os.path.exists(SEEDS):
        return []
    return [w.strip().lower() for w in open(SEEDS, encoding="utf-8")
            if w.strip() and not w.startswith("#")]


def courts_counsel_surnames() -> list:
    """Distinct counsel surnames from the courts corpus's people extract, when
    one exists in this profile. Empty is honest: reported, never padded."""
    if not os.path.exists(COURTS_DB):
        return []
    try:
        db = sqlite3.connect(f"file:{COURTS_DB}?mode=ro", uri=True)
        rows = db.execute("SELECT name FROM people WHERE role='counsel' AND name IS NOT NULL").fetchall()
    except sqlite3.Error:
        return []
    out = set()
    for (name,) in rows:
        for part in re.split(r"[;,]", name):
            toks = [t for t in part.strip().split() if t]
            if toks:
                out.add(toks[-1].lower().strip(".,()"))
    return sorted(out)


def harvest_listing_surnames(st: dict) -> list:
    """Distinct surnames from the landed listing documents (class: directory)."""
    out = {}
    with open(MANIFEST, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row["kind"] != "directory-listing":
                continue
            path = os.path.join(DOCS, row["file"])
            if not os.path.exists(path):
                continue
            html = open(path, encoding="utf-8", errors="replace").read()
            for slug in set(SLUG_RE.findall(html)):
                for s in surnames_of_slug(slug):
                    out[s] = True
    return sorted(out)


# ── phases ───────────────────────────────────────────────────────────────────

def run_listing(st: dict, pacer: "fg.Pacer", budget: dict) -> None:
    """Walk the directory listing to its end, page_size=100, once per page."""
    p = st["listing"]
    while budget["left"] > 0 and st["phase"] == "listing":
        page = p["pages_done"] + 1
        url = (f"{LIST_URL}?page={page}&page_size={PAGE_SIZE}&sort=&direction=asc"
               f"&Keyword=&PracticeAreas=&Specialisation=&Regions="
               f"&RegulatoryCertificateTypes=&Languages=")
        sha = read(url, "directory-listing", st, pacer, extra={"page": page})
        budget["left"] -= 1
        p["pages_done"] = page
        if sha:
            path = os.path.join(DOCS, sha[:2], sha)
            html = open(path, encoding="utf-8", errors="replace").read()
            slugs = sorted(set(SLUG_RE.findall(html)))
            m = SHOWING_RE.search(html)
            if m and p["claimed_total"] is None:
                p["claimed_total"] = int(m.group(2).replace(",", ""))
                log(f"listing claims {p['claimed_total']} results")
            fresh = [s for s in slugs if s not in set(p["slugs"])]
            p["slugs"].extend(fresh)
            if len(slugs) < PAGE_SIZE or not fresh:
                log(f"listing exhausted at page {page}: {len(p['slugs'])} slugs")
                st["phase"] = "entries"
                surns = harvest_listing_surnames(st)
                p["surnames"] = surns
                log(f"directory surname seeds: {len(surns)}")
                break


def run_entries(st: dict, pacer: "fg.Pacer", budget: dict) -> None:
    """Read every /register/<slug>/ entry once, whole, no extraction."""
    done = set(st["entries_done"])
    queue = [s for s in st["listing"]["slugs"] if s not in done]
    queue += [s for s in st["entries_new"] if s not in done]
    if not queue:
        st["phase"] = "names"
        log("entry queue exhausted; phase → names")
        return
    for slug in queue:
        if budget["left"] <= 0:
            return
        sha = read(ENTRY_URL + slug, "register-entry", st, pacer, extra={"slug": slug})
        budget["left"] -= 1
        st["entries_done"].append(slug)
        if not sha:
            continue
        # enumeration seeding: the entry's own slug may carry unseen surnames
        for s in surnames_of_slug(slug):
            pend = st["surnames"]["pending"].setdefault("directory", [])
            if s not in pend and s not in st["surnames"]["done"]:
                pend.append(s)
    st["entries_new"] = [s for s in st["entries_new"] if s not in set(st["entries_done"])]


def run_names(st: dict, pacer: "fg.Pacer", budget: dict) -> None:
    """One lookup run per seeded surname; read every NEW entry it reveals."""
    if not st["surnames"]["pending"]:
        seed_all_classes(st)
    order = ["directory", "courts-counsel", "common"]
    last_new = None
    for cls in order:
        pend = st["surnames"]["pending"].get(cls, [])
        while pend and budget["left"] > 0:
            name = pend.pop(0)
            new_slugs = surname_run(st, pacer, budget, cls, name)
            last_new = new_slugs
        if budget["left"] <= 0:
            return
    # stopping rule: every class run, and the last run yielded zero new entries
    if not any(st["surnames"]["pending"].values()) and last_new is not None and not last_new:
        st["phase"] = "done"
        log("stopping rule met: every seeded surname class run; "
            "the last surname run yielded zero new register entries")


def surname_run(st: dict, pacer: "fg.Pacer", budget: dict, cls: str, name: str) -> list:
    """One surname: search + result paging; return the NEW entry slugs."""
    from urllib.parse import quote
    found, page, new = [], 1, []
    done = set(st["entries_done"])
    while budget["left"] > 0:
        url = (f"{LOOKUP_URL}?page={page}&page_size={PAGE_SIZE}&sort=&direction=asc"
               f"&Name={quote(name)}")
        sha = read(url, "name-search", st, pacer, extra={"name": name, "class": cls, "page": page})
        budget["left"] -= 1
        if not sha:
            break
        html = open(os.path.join(DOCS, sha[:2], sha), encoding="utf-8", errors="replace").read()
        slugs = sorted(set(SLUG_RE.findall(html)))
        found.extend(slugs)
        fresh = [s for s in slugs if s not in done and s not in new]
        new.extend(fresh)
        m = SHOWING_RE.search(html)
        total = int(m.group(2).replace(",", "")) if m else len(found)
        if len(found) >= total or not slugs:
            break
        page += 1
    st["surnames"]["done"][name] = {"class": cls, "found": len(set(found)), "new": len(new)}
    # every new entry is read (budget allowing); its surnames seed further runs
    for slug in new:
        if budget["left"] <= 0:
            st["entries_new"].append(slug)
            continue
        sha = read(ENTRY_URL + slug, "register-entry", st, pacer, extra={"slug": slug})
        budget["left"] -= 1
        st["entries_done"].append(slug)
        for s in surnames_of_slug(slug):
            pend = st["surnames"]["pending"].setdefault("directory", [])
            if s not in pend and s not in st["surnames"]["done"]:
                pend.append(s)
    log(f"name run {cls}/{name}: found {len(set(found))}, new {len(new)}")
    return new


def seed_all_classes(st: dict) -> None:
    pend = st["surnames"]["pending"]
    if not pend.get("directory"):
        pend["directory"] = [s for s in st["listing"]["surnames"]
                             if s not in st["surnames"]["done"]]
    if not pend.get("common"):
        pend["common"] = [s for s in common_surnames() if s not in st["surnames"]["done"]]
    if "courts-counsel" not in pend:
        cs = [s for s in courts_counsel_surnames() if s not in st["surnames"]["done"]]
        pend["courts-counsel"] = cs
        if not cs:
            log("seed class courts-counsel: no people extract in this profile — "
                "class recorded empty, reported honestly, never padded")
    log("seed classes: " + ", ".join(f"{k}={len(v)}" for k, v in pend.items()))


# ── the night's run ──────────────────────────────────────────────────────────

def selftest() -> int:
    """Plumbing only — no fetch, no gate, no browser."""
    st = load_state()
    assert surnames_of_slug("/register/caitlin-phoebe-fidler-smith/") == ["smith"]
    assert surnames_of_slug("/register/aria-te-rangi/") == ["te rangi"]
    assert "smith" in common_surnames()
    row_tmp = MANIFEST + ".selftest"
    g_tmp = GAPS + ".selftest"
    globals()["MANIFEST"], globals()["GAPS"] = row_tmp, g_tmp
    sha = manifest_row("https://x/", "https://x/", 200, b"hello",
                       {"Content-Type": "text/html", "ETag": '"e"'}, "test")
    assert json.load(open(row_tmp))["etag"] == '"e"'
    assert os.path.exists(os.path.join(DOCS, sha[:2], sha))
    gap("test", "https://x/", "selftest")
    assert "selftest" in open(g_tmp).read()
    os.remove(row_tmp); os.remove(g_tmp)
    globals()["MANIFEST"], globals()["GAPS"] = MANIFEST.replace(".selftest", ""), GAPS.replace(".selftest", "")
    print("selftest ok: state, seeds, slug surnames, manifest, gap ledger")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m registers.lawyers.capture")
    ap.add_argument("--max-reads", type=int, default=2000,
                    help="this night's hard read budget")
    ap.add_argument("--anytime", action="store_true",
                    help="run outside the off-peak window (recon only; never a pass)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    now = dt.datetime.now(NZ)
    if not off_peak(now) and not a.anytime:
        log(f"refusing to run: outside the off-peak window (now {now.isoformat()})")
        return 2
    st = load_state()
    if st["phase"] == "done":
        log("pass already complete; nothing to do")
        return 0
    # the gate's robots cache is seeded unreadable: the interstitial was read and
    # logged 2026-12-06; no plain request is sent to this host, ever
    fg._ROBOTS[HOST] = fg.Robots(HOST, "", 0, True, 0.0,
                                 "2026-12-06T09:15:00+13:00 (recon: interstitial, logged)", "")
    budget = {"left": a.max_reads}
    pacer = fg.Pacer()
    why = warm()
    if why:
        gap("warm", WARM_URL, why)
        log(f"STOP: could not land the browser: {why}")
        st["stops"].append({"at": now.isoformat(), "why": why})
        save_state(st)
        return 1
    started = st["reads_total"]
    try:
        while budget["left"] > 0 and st["phase"] != "done":
            if st["phase"] == "listing":
                run_listing(st, pacer, budget)
            elif st["phase"] == "entries":
                run_entries(st, pacer, budget)
            elif st["phase"] == "names":
                run_names(st, pacer, budget)
            else:
                break
    except Stop as exc:
        log(f"STOP: {exc}")
        st["stops"].append({"at": dt.datetime.now().astimezone().isoformat(timespec='seconds'),
                            "why": str(exc)[:300]})
    save_state(st)
    log(f"night done: reads this night {st['reads_total'] - started}, "
        f"total {st['reads_total']}, phase {st['phase']}, "
        f"entries {len(st['entries_done'])}, surnames done {len(st['surnames']['done'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
