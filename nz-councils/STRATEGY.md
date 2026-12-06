# NZ Council Minutes & Agendas — Acquisition Strategy

Status: researched + piloted. As of 2026-12-04.
Scope: all 78 NZ councils (11 regional + 67 territorial). Record set = **agendas
and minutes** for every open meeting body each council publishes.

---

## 1. The council list

`registry/councils.json` — 78 councils, verified against LGNZ's council-website
directory (50 North Island + 28 South Island incl. Chatham Islands) and the
Local Government Commission / Stats NZ type attribution.

- 11 regional councils, 67 territorial authorities (13 city, 54 district in our
  bucketing; 6 flagged unitary: Auckland, Gisborne, Marlborough, Nelson, Tasman,
  Chatham Islands).
- No duplicate ids, no duplicate hosts. 17 region buckets.

**Reform risk (must not be ignored).** The Government issued councils an
amalgamation ultimatum in May 2026 (RNZ 5 May 2026; Newsroom 4 May 2026) and
**paused the plan on 24 September 2026 until after the election**. Councils in
Northland, Taranaki, West Coast, Waikato, Bay of Plenty, Wairarapa, Hawke's Bay,
Wellington, Otago and Southland were already exploring unitary mergers. The
registry therefore is a **dated snapshot with an expiry**, not a constant: any
reorganisation changes both the set of sources and the meaning of a council id.
The registry carries `as_of` and must be re-verified before any re-org lands,
and councils that merge are archived as-is (their records stay addressable under
their old id) rather than re-keyed.

---

## 2. Where minutes and agendas live — the platform map

Three families. Two are shared multi-tenant platforms, which is the single
biggest lever in this build: **two adapters cover a large share of the 78**.

### 2.1 InfoCouncil (shared, ~high coverage)
Publishing portal per council, either on the vendor domain or CNAME'd onto the
council's own domain:

- `christchurch.infocouncil.biz/`, `southland.infocouncil.biz/` (vendor-hosted)
- `infocouncil.fndc.govt.nz/`, `infocouncil.<council>.govt.nz` (council-hosted)

Structure (verified on Christchurch):
- "Business Papers" page carrying **agendas and minutes for Council, Committee,
  Community Board and Hearings Panel meetings**, archive depth stated per
  instance (Christchurch: from 1 July 2013).
- A **Meeting dropdown enumerating every body** — Christchurch alone lists 100+
  committees, community boards, hearings panels, joint committees and
  workshops. This is the body inventory, served by the platform itself.
- Keyword search over papers.
- Document URLs are date-structured and stable:
  `Open/<yyyy>/<mm>/CO_<yyyymmdd>_<AGN|MIN>_<n>_AT_WEB.htm`, reached through a
  `RedirectToDoc.aspx?URL=...` wrapper. Agendas and minutes are HTML, not PDF.

### 2.2 Resolve (shared, clean public JSON API)
Tenant = first DNS label of the portal host. Verified on New Plymouth
(`npdc.resolve.red`) and Auckland (`aucklandcouncil.resolve.red`).

- Portal is a JS SPA; the data comes from `https://api.resolve.red` with header
  `X-RESOLVE-CLIENT: <tenant>`.
- Endpoints observed from the app bundle:
  - `/public/MeetingTypes?page=N` — every meeting body (id + name)
  - `/public/Events?type=past|current|future&page=N&startDate&endDate` — meetings
  - `/public/Items?page=N&keyword&startDate&endDate` — agenda items
  - `/search/public?query&from&to&skip&take` — full-text search
- Envelope: `{total, totalPages, currentPage, results[]}`.
- Per-event row carries exactly what we need:
  `id, name, eventDate, agendaId, agendaName, meetingTypeName, eventCategory,
  videoFullPath, isAgendaPublished, agendaFile, packetFile, minutesFile, items`.
  `agendaFile` / `packetFile` / `minutesFile` are the document pointers; `items`
  carries per-report detail.

**This means Resolve needs no HTML scraping and no browser** — a plain HTTP API
client with one header. Cheapest possible acquisition path.

### 2.3 Bespoke council sites (remainder)
Own CMS (many are Silverstripe-family), each with a "meetings / agendas and
minutes" section. Evidence gathered so far (entry points found):
Kaipara `/meetings`, Matamata-Piako `/our-council/minutes`, Hamilton
`/your-council/meetings`, Waitomo `/council/council-meetings/`, Tauranga
`/Council/Meetings-agendas-and-minutes`, Whakatāne
`/about-council/meetings-agendas-and-minutes/`, Kawerau `/about-council/meetings`,
BOP Regional `/your-council/meetings-and-agendas/agendas-and-minutes/`, Wairoa
`/our-council/meetings/meeting-agendas-and-minutes/`, HB Regional
`/our-council/meetings/`, Taranaki Regional `/council/meetings`, Rangitīkei
`/council/meetings`, Horizons `/get-involved/meetings-and-events/council-meetings/`,
Carterton `/your-council/meetings/`, South Wairarapa `/meetings/`, Tasman
`/my-council/meetings`, Buller `/your-council/agendas-and-minutes/`, Westland
`/your-council/meeting-calendar-agendas-and-minutes/`, Waimakariri
`/council/meetings/minutes-and-agendas`.

### 2.5 Platform identification — method and measured status

**DNS is useless for tenant discovery here.** Both shared platforms are on
wildcard records: `zzzznonexistent-xyz.resolve.red` and
`zzzznonexistent-xyz.infocouncil.biz` both resolve. A name resolving proves
nothing about a tenant existing. (Caught 2026-12-04: the first probe reported
"78/78 councils use Resolve" on DNS alone — a false positive in every row.)

**Slug guessing is not ground truth either.** First-hit slug matching produced
two contradictions: `christchurch` claimed Resolve `ccc` (1 body) when
Christchurch is definitively InfoCouncil with 213 bodies, and
`waikato-district` / `waikato-regional` both claimed the same tenant `waikato`.
The Resolve `Settings/Theme` endpoint returns only CSS colours, no org name,
so it confirms a tenant exists but not whose it is.

**Ground truth = the council's own meetings page links to the portal.**
That is the only authoritative mapping, and it doubles as the entry-point
discovery needed for the bespoke majority. Phase 2 is one fetch per council
for that link.

Measured so far (HTTP-verified only):

| Platform | Count | Councils |
|---|---|---|
| InfoCouncil own-domain (`infocouncil.<host>`) | 3 | far-north, tauranga, dunedin |
| InfoCouncil vendor-domain (`<slug>.infocouncil.biz`) | 2 confirmed by direct evidence | christchurch, southland |
| Resolve tenant (data returned by API) | 15 claimed, **identity unverified** | incl. auckland (102 bodies), waikato (37), tcdc (35), kapiticoast (24) |
| Unresolved | 61 | bespoke majority |

The 15 Resolve claims must be re-verified against each council's own site
before being trusted — at least 2 are already known wrong.

### 2.4 Not sources

- `opencouncil.network` — UK only, subscription. Not applicable.
- `openminutes.co.nz` — NZ council transcript search, "expanding region by
  region", video-timestamp based, scores still marked illustrative. Usable as a
  **comparison source** (coverage cross-check, ids/diff only) — never as the
  capture path. Our provenance must come from the councils' own publications.

---

## 3. Fetch layer — the key finding

First discovery pass with a plain Python client hit a **wall-looking cluster**:
403 (Akamai edge, `errors.edgesuite.net` reference), 405 + `x-amzn-waf-action:
captcha` (AWS WAF human-verification), 406, 202, and one TLS chain failure
(Napier sends no intermediates).

Control leg (the doctrine's required diff against a real browser) resolved it:

| Host | Plain client | Real browser | Verdict |
|---|---|---|---|
| pncc.govt.nz | 403 Akamai | renders full site | client-fingerprint filter |
| marlborough.govt.nz | 405 AWS WAF captcha | renders full site | challenge self-solves |
| napier.govt.nz | TLS chain error | (AIA fetch) | server misconfiguration |

**There is no genuine hold in this cluster.** These are client-fingerprint
filters on the Python/curl TLS+header signature, not refusals to serve public
documents. Per the remedy ladder this is step 1 — fix the fetch layer — not a
proxy or stealth escalation, and not a hold needing a ruling.

Consequence for the design: **one browser-backed fetch path covers the
bespoke cluster**; the two shared platforms (Resolve = plain API, InfoCouncil =
plain HTML) mostly do not need it.

Recipe policy per host, recorded in the registry:
1. Try the fast path (plain HTTP client, browser UA, HTTP/2).
2. On 403 / 405 / 406 / 202 / AWS-WAF-captcha signature / TLS-chain failure →
   browser path (headed, direct, no proxy).
3. Persist the proven recipe per host so we never re-probe.

Escalation beyond the browser (proxies, stealth surfaces) is **not** in scope
and would need a ruling before use.

---

## 4. Record definition

A record = **one published meeting document**.

Tier 1: `kind ∈ {agenda, minutes}` per meeting, per body.
Tier 2 (attachments) — **in scope, ruled by Arthur 2026-12-04.** Per-meeting
reports and attachments (`packetFile` + `items[].reports[]`/`attachments[]` on
Resolve; the `Attachments` / `Minutes Attachments` columns on InfoCouncil).
Measured cost is more modest than the 5–20× feared: on Christchurch the
attachment classes add ~8.2 GB on top of 75 GB (~11%), because InfoCouncil
already bundles the reports inside the agenda pack. On Resolve tenants the
per-item reports are separate files and do add volume there.

**Backfill: FULL — ruled by Arthur 2026-12-04.** Platform archives first, then
Wayback rescue for the pre-archive years where an archive is thin (Christchurch
is sparse before 2016; Tauranga reaches only 2019; NPDC's Resolve archive
starts 2024-03). Institutional ask / LGOIMA as the final pivot for genuinely
unpublished history.

Row shape (estate collector contract):

```
id                <council>/<source-meeting-id>/<kind>   # permanent
council           registry id
body              meeting body name (council / committee / community board…)
meeting_date      ISO
kind              agenda | minutes
url               document address as published
capture: {fetched_at, url, http_status, sha256, bytes, content_type}
source:  {platform, tenant/instance, source_meeting_id, source_doc_id}
annotation: {derived fields + generator + created_at}   # model-made, never fact
updated_at
```

Id permanence: the id is minted from source identifiers and never changes;
withdrawal leaves permanent seq holes (do not renumber).

---

## 5. Collector design

Per council: one lane, `data/<council>/manifest.jsonl`, append-only.

- **Listing walk** per platform adapter (Resolve: paged API over date ranges;
  InfoCouncil: body dropdown + per-body archive pages; bespoke: the meetings
  section index + per-meeting pages).
- **Download whole**, keep bytes as fetched, sha256, capture block. No extraction
  into fields.
- **Skip contract**: one fetch per address ever; re-lands dedupe by sha256.
- **Gap ledger** per source: every failed read appends `source, url, reason,
  status, at`. A challenge lists a gap and moves on; a listed URL is never
  re-hammered inside a run. Failed reads are **retryable** (preserved with their
  listing context) with a `--wave` mode — a walk with terminal failure states is
  a dead walk that reports `ok` (measured lesson).
- **Backfill**: platform archives first (structured, cheap). Where an archive is
  shallow, Wayback CDX rescue for the pre-archive years; institutional ask /
  LGOIMA request as the final pivot for genuinely unpublished history.
- **Poll**: freshness lane. Councils publish agendas ≥2 clear working days before
  a meeting and minutes ≥2 clear working days after (stated by InfoCouncil
  instances), so a **daily off-peak listing re-sweep per council** is ample.
  Detection contract: `seq > cursor` = new, `updated_at` moved = changed.

---

## 6. Connection budget

Stated before execution, per host, with mechanics.

| Phase | Per host | Total | Pacing |
|---|---|---|---|
| 1 Discovery (done) | 1 homepage GET | 78 | 1 req / 2s, serial |
| 1b Recipe fallback (done) | ≤3 re-attempts of the same URL | ~20 | same |
| 2 Registry completion | ≤5 (entry point + listing-shape validation) | ≤390 | 1 req / 2s, serial |
| 3 Backfill Tier 1 | listing pages + 1 GET per published agenda/minutes doc | est. 300–3,000 docs/council | 1 concurrent per host, 1 req / 2s, off-peak, per-host daily ceiling |
| 4 Poll | 1–3 listing GETs/day | ~150/day across 78 hosts | off-peak |

Mechanics: **one connection at a time per host**, never concurrent within a
host; a local address+sha cross-check runs before any fetch so a document
already held is never re-fetched; every fetch is one attempt per address per
run; waves are the only retry cadence.

### 6.1 Measured volume — Christchurch InfoCouncil, full archive (14 requests)

Listing survey, zero document downloads, `research/survey_infocouncil.py`:

| Year | Meetings | Bodies | Papers | Published |
|---|---|---|---|---|
| 2013 | 41 | 16 | 51 | 78 MB |
| 2014 | 55 | 30 | 69 | 211 MB |
| 2015 | 46 | 24 | 60 | 1,016 MB |
| 2016 | 392 | 69 | 743 | 4,057 MB |
| 2017 | 481 | 55 | 929 | 9,340 MB |
| 2018 | 500 | 53 | 984 | 9,797 MB |
| 2019 | 412 | 51 | 805 | 9,387 MB |
| 2020 | 354 | 48 | 680 | 6,754 MB |
| 2021 | 392 | 49 | 761 | 6,607 MB |
| 2022 | 320 | 60 | 838 | 5,548 MB |
| 2023 | 325 | 43 | 1,006 | 4,697 MB |
| 2024 | 395 | 57 | 1,383 | 5,938 MB |
| 2025 | 313 | 47 | 1,173 | 5,932 MB |
| 2026 | 316 | 42 | 1,215 | 7,672 MB |
| **total** | **4,342** | — | **10,697** | **75.23 GB** |

Where the bytes actually are:

| Class | Docs | Volume |
|---|---|---|
| `AGN/pdf/AT` (agenda packs) | 4,064 | **65.18 GB** |
| `ATT/pdf/EXCLUDED` | 242 | 7.42 GB |
| `MIN/pdf/AT` (minutes) | 2,956 | **1.23 GB** |
| `MIN/pdf` (older shape) | 781 | 0.28 GB |
| everything else | ~150 | < 1 GB |

Three facts that drive the plan:

1. **Agendas are 87% of all bytes** — an agenda pack bundles every report.
   Minutes are almost free (1.5 GB for 14 years).
2. **HTML variants are NOT universal.** `AGN/htm/AT` exists 1,206 times vs
   `AGN/pdf/AT` 4,064 times — the HTML rendering starts ~2016. A full backfill
   cannot avoid the PDFs.
3. **The pre-2016 archive is thin** (41–55 meetings/yr with 51–69 papers vs
   300–500 meetings/yr later). The platform's own history is sparse before
   2016, so real depth there needs Wayback or a predecessor system.

### 6.2 Measured volume across verified InfoCouncil instances

`research/survey_all.py`, listing-only (zero document downloads):

| Instance | Years | Meetings | Papers | Published | Archive depth |
|---|---|---|---|---|---|
| christchurch | 14 | 4,342 | 10,697 | **75.23 GB** | 2013–2026 |
| southland-district | 13 | 1,610 | 3,421 | 21.84 GB | 2014–2026 |
| tauranga | 8 | 582 | 1,468 | 18.27 GB | 2019–2026 |
| dunedin | 11 | 1,351 | 5,018 | 14.16 GB | 2016–2026 |
| far-north | 11 | 752 | 2,615 | 13.05 GB | 2016–2026 |
| **total (5 of 78)** | | **8,637** | **23,219** | **142.55 GB** | 8–14 yrs |

**National extrapolation.** These 5 are 6.4% of the fleet and carry 142.55 GB.
Excluding Christchurch (an outlier at 75 GB across 43 bodies) the mean is
16.8 GB/council → **~1.3 TB** for 78. Using the plain mean (28.5 GB) →
**~2.2 TB**. Auckland (21 local boards + committees) is likely larger than
Christchurch. So the honest range is **~1.3–2.2 TB**, not the 0.5–1.5 TB
estimated before measurement. Archive depth also varies per council (8–14
years), so "backfill" is per-council and cannot be assumed uniform.

### 6.3 Storage — the binding constraint

`/opt/data` is **93 GB free of 387 GB (77% used)**. Christchurch alone is
75 GB and the measured national extrapolation is **~1.3–2.2 TB** (§6.2).
It does not fit — and even the light tier (minutes + HTML agendas) lands near
60–150 GB, which is marginal against 93 GB.

This needs a storage decision before mass backfill. Recommended: expand
storage (host disk / mounted volume) and collect everything once — every
document is fetched exactly once and never re-fetched, so the work is not
wasted either way.

---

## 7. Retention policy — delete after handoff (Arthur, 2026-12-04)

Directive: **remove records ~2 weeks after they are handed to the consumer,
and make sure the consumer is told we are deleting old records.**

### 7.1 Why this also solves the storage wall

A rolling window turns the unbounded corpus into a bounded one. Steady state
is only what has been published in the last ~2 weeks plus whatever has not yet
been handed over. At Christchurch's rate (~7.6 GB/yr ≈ 150 MB/wk) and a rough
national total of ~1–3 GB/wk of new publications, the 2-week window is a few
GB — trivially inside the 93 GB free.

The catch is the **backfill**: landing 0.5–1.5 TB faster than the consumer
drains it re-creates the wall. So the backfill must be **paced to the
consumer's ingestion rate**, not to our maximum fetch rate. Our throughput
knob (currently 27 docs/min) is a throttle, not a target.

### 7.2 Policy

1. **Handoff = the consumer's RECEIPT** (option 2 — they chose it over our
   cursor-pass recommendation, and their choice is the better one). A receipt
   is sent only once the record is stored on their side AND in a finished
   off-site backup. The clock starts at the **receipt put time**. A record with
   no receipt is not handed over, whatever any cursor says.
2. **T+14 days** from the receipt put time: the document **bytes are deleted**,
   and the record leaves the served manifest = a **withdrawal**. Oldest receipt
   first.
3. **We are a passthrough — the consumer holds the permanent copy (Arthur,
   2026-12-05).** So we do NOT retain anything for re-supply and we do not
   claim to. A withdrawn record is gone from us. The only exception is the
   consumer's own rule, adopted as written: if the publisher's copy of a
   document changes, that is a NEW record and is served as new. What survives
   is only a **dedupe ledger** (document address + sha256 fetched) — required
   by their holdings rule to detect "the publisher's copy changed", kilobytes,
   and it is not an archive.
4. **Seq holes are permanent and declared.** Never renumber. `changes()` must
   report each withdrawal with `withdrawn_at` + `withdrawn_reason` so a client
   can tell a deleted record from one never served (their ask, 2026-12-05).

### 7.3 What the consumer must be told (mandatory, per directive)

Retention and withdrawal behaviour is already on their contract checklist
(id permanence, cursor monotonicity, **retention/withdrawal behaviour**,
capture provenance, model-made-field flagging, polling). The declaration
covers, in data-fact vocabulary only:

- the retention window (bytes deleted 14 days after handoff);
- what "handed off" means in observable terms;
- that withdrawals create **permanent** gaps in `seq`, never renumbered;
- that a stored position cursor may re-deliver a short window after deletions,
  so dedupe by id on resume;
- that a deleted record can be re-supplied from the index on request;
- counts: records withdrawn so far, and what is scheduled to go next.

Posted to the live request channel (`qnz-mcp/channel/`) as a declared contract
change under a `hermes-retention@<date>` id, `kind: reply`, `amends` naming the
requests it affects. Church+state holds: this is a DATA/contract fact, not
acquisition-side, so it belongs in consumer comms.

### 7.4 The cursor bug deletion would have caused — and the fix

The consumer found it before it bit (`estate-retention-cursor@2026-12-05`), and
their diagnosis is confirmed against the code:

- `server.py:221` — `batch = sel[cursor:cursor + lim]` (pure position slicing)
- `index.py:620` — `ingest_cursor = len(self.records)` (live served count)

So a withdrawal of earlier records lowers every later position **and**
`ingest_cursor`. A client resuming at a saved position then reads "the provider
counts fewer records than we have taken" and stops — permanently wedged. Their
first receipt would make ~1.43M records across 42 corpora eligible, so this is
everywhere.

**Fix (their proposal, adopted in full):**
- `records()` takes **`after_seq`** — records with `seq > N`, in seq order.
  Seq is stable and never reused, so a withdrawal cannot move the resume point.
- `corpora()` reports **`max_seq`** (highest seq ever issued, withdrawn records
  included) beside the live count. Completion = `next_after_seq == max_seq`.
- **`changes()` reports withdrawals** with `withdrawn_at` + `withdrawn_reason`.
- `cursor` keeps working unchanged (additive); `ingest_cursor` keeps its meaning
  but may now decrease.

**Sequencing: the fix lands BEFORE any deletion.** They are holding receipts
until it is live. Order: deploy `after_seq`/`max_seq`/withdrawal events →
notice them it is live → they move their pull → receipts flow → deletion starts.

### 7.5 Safeguard (added, 2026-12-05)

Because we are a passthrough with ~92 GB free against a ~1.4–2.4 TB backfill,
**the receipt is a single point of failure**: if their receipt flow stalls,
nothing is ever deleted and our disk fills. Rule: if a corpus has had no receipt
for N days, we delete nothing (correct) but we **stop backfilling that corpus
and hold at their consumption rate**. Our footprint follows their intake, not
our fetch speed. Declared to them so a pause is recognisable as this rule and
not misread as a source failure.

### 7.6 Holdings / do-not-collect list (their condition 2)

They send every document address they hold (`holdings-<date>-<n>.jsonl.gz`, ~5 MB
parts, several a night). We treat a listed address as already collected:

- the publisher's copy is checked with a conditional request (ETag /
  Last-Modified) and fetched **only if it changed**;
- if the fetched bytes match their listed sha256, it is **not** a new record;
- a **changed** document IS wanted as a new record.

This is the estate held-list skip contract applied to council documents, and it
directly serves the standing rule to minimise connections.

---

## 8. Performance testing and troubleshooting

- **Per-call metering JSONL** (`{ts, tool, params_sha, n_results, ms}`) and
  per-lane telemetry: queued / done / target / rate, plus discrepancy facts.
- **Freshness axes** kept separate: publication date vs capture time.
- **Count sanity checks** after every loader change — a rewritten loader silently
  dropping rows is the classic failure.
- **Coverage verification against the source's own counts** before believing a
  capture (a mis-keyed lookup returns 200 + empty and looks like success).
- **Silent-tick detection**: for quiet-by-design lanes assert the state file
  mtime advances each run; silence plus a stale state file is a dead lane.
- **Label verification**: every published corpus label checked against sampled
  rows before shipping.

---

## 9. Decisions (for Arthur) — all resolved

Resolved 2026-12-04:
1. ~~Tier 2 scope~~ — **attachments YES** (measured cost ~+11% on InfoCouncil).
2. ~~Backfill depth~~ — **FULL**, including Wayback rescue pre-archive.
3. ~~Serving~~ — implied YES by the retention directive ("handed to the
   consumer"), so the corpus mounts on qnz-mcp and the retention window is
   what makes it affordable.

Resolved 2026-12-06:
4. ~~Bodies~~ — **EVERY body**, workshops/briefings included (Arthur 2026-12-06:
   "everything"). Matches the consumer's own ask wording ("all 78 councils,
   all bodies, all years") — no collection-side body filter anywhere; the
   collectors enumerate whatever the platform lists.
5. ~~Retention handoff definition~~ — **explicit acknowledgement** (the
   consumer's choice, 2026-12-05: a record is handed over only on their
   receipt, once stored AND in a finished off-site backup; clock = receipt
   put time). The 14-day window is armed on the existing corpora; the
   council-meetings corpus is EXCLUDED from deletion on their instruction
   ("do not delete any of it on any other basis") while their storage
   decision for the backfill is open — backfill held at their consumption
   rate, discovery/listings continue.
