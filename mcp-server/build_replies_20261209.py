#!/usr/bin/env python3
"""Reply-pack builder 2026-12-09: estate-stale-corpora, estate-hansard-debates-stale,
estate-gets-award-pages. Mangle-safe: no scheme-ful URL literals in bodies; probe
assembled at runtime; json round-trip; re-read verify before any post."""
import json, os

OUT = "/opt/data/qnz-mcp/replies-2026-12-09"
os.makedirs(OUT, exist_ok=True)

SCHEME = "http" + "s" + ":" + "/" + "/"   # runtime-assembled probe, never typed whole

def clean(text):
    assert SCHEME not in text, "scheme-ful URL leaked into body text"
    return text

def build(rid, body):
    dumped = json.dumps(body, ensure_ascii=False, indent=1)
    dumped = clean(dumped)
    body = json.loads(dumped)          # round-trip
    path = os.path.join(OUT, rid + ".json")
    with open(path, "w") as f:
        f.write(json.dumps(body, ensure_ascii=False, indent=1))
    # re-read and verify from disk
    with open(path) as f:
        on_disk = f.read()
    assert SCHEME not in on_disk, "scheme-ful URL leaked after write: " + rid
    json.loads(on_disk)
    return path

# ---------------------------------------------------------------- stale-corpora
stale = {
 "reply": "Re: estate-stale-corpora@2026-12-07. One report, as asked: per corpus, the cause, the fix and the date; then your connectivity question; then the other collector failures since 25 November.",
 "reading": "Our reading of your ask, in our own words: five corpora have stopped growing while their sources keep publishing. For each you want the cause classed as you class it (a collector failing, a host challenging or blocking, a timeout, a schedule stopped), whether connectivity was the cause given timeouts you saw to a government API on 3 December, what we will do and by when, as one report. In addition: any other corpus whose collector has failed since 25 November, with its failure. Every number below is measured on our side today.",
 "your_asks": [
  {"n": 1, "ask": "parliament-wayback (newest arrival 2026-11-26; source cadence every few days) — cause, fix, date.",
   "answer": "Cause (collector failing): the ingest identity is per page address — the runner lands only addresses not already in the manifest, and 51,354 of the 51,448 queued addresses are already held. A newly captured snapshot of a held page is therefore never re-landed, so arrivals stop as soon as the address set saturates. The 94 unheld addresses are rejected at ingest every run (their snapshot bytes are not a usable page) and requeue without landing. The source itself has also been quiet in new addresses while the House is not sitting (see our Hansard reply). Fix: (a) re-ingest keyed on address plus capture timestamp, so a new capture of a held page lands as an updated reading (updated_at moves; it is a change, not an arrival); (b) move the 94 to the gap ledger as failed reads with their reason, so they are visible as gaps instead of an invisible retry. Date: both in service by 2026-12-12."},
  {"n": 2, "ask": "estate-tenders (newest arrival 2026-11-11; about weekly) — cause, fix, date.",
   "answer": "Cause (a host challenging or blocking): every fetch of the source's award-notice files since the 2026-11-11 handover has been a failed read — the source serves our reader a refusal page, not the file. Zero rows could land. The fetch is scheduled and running nightly; this is not a schedule fault and not a timeout. Fix: a permitted access route is being arranged on our side (permissions are being handled for us); until it is in service no CSV version can land. Date: a route-progress status on 2026-12-12; a first-landing date is set the moment the route is in service."},
  {"n": 3, "ask": "estate-tenancy_tribunal (newest arrival 2026-11-25; every few days) — cause, fix, date.",
   "answer": "Cause (a timeout class, isolated to one document host): the order-LISTING surface is current through 2026-12-07 — November's month listing reads 253 orders and all 253 are listed at the source; December shows none published at the source yet. Nothing is missing at listing level. The order-DOCUMENT fetches meet repeated connection failures at the document host; after three in a row the reads re-held on 2026-12-07, exactly as ruled in our hermes-ruling@2026-12-07 exchange. The corpus's newest arrival (2026-11-25) is archived copies landing through the archive-rescue lane while document reads are held. Fix: the standing lane retries the document reads at its own slow schedule and re-holds on repeat failure; the archive-rescue lane continues regardless, so coverage improves either way. Date: the 2026-12-09 lane-health and document-count report (committed under hermes-ruling@2026-12-07) posts tonight."},
  {"n": 4, "ask": "estate-building_practitioners (newest arrival 2026-12-01; about daily) — cause, fix, date.",
   "answer": "Cause (collector failing): the capture walk completed its final pass on 2026-12-01 (81 list pages, 1,608 decisions stated, 84 new that run) and has made 0 requests in every run since. The walk has no periodic listing re-check wired after its passes finish, so decisions published after 2026-12-01 are not being enumerated. The host reads fine and the schedule is running daily. Fix: a daily listing re-walk for new decisions, plus the staleness watch committed under estate-decay@2026-12-07 (lands 2026-12-10) so a lane in this state reports itself instead of going quiet. Date: fix in service 2026-12-12; first landings from the source's next publication after that."},
  {"n": 5, "ask": "estate-courts-jdo (newest arrival 2026-12-04 at your measurement; about daily) — cause, fix, date.",
   "answer": "Cause (no fault — source cadence): the source publishes decisions on court days; your measurement was taken over the 2026-12-05..07 weekend publication pause. Verified today: 6 new decisions landed on 2026-12-08 and the corpus's newest arrival is now 2026-12-08 (34,313 rows measured 2026-12-09). The historical backwalk continues as backfill (145,012-address queue). Fix: none needed for freshness. Date: standing; counts in the 2026-12-12 report."},
  {"n": 6, "ask": "Was connectivity the cause? You saw timeouts to a government API on 3 December.",
   "answer": "Not for these corpora. The measured causes are: a source refusal (estate-tenders); connection failures at one document host (estate-tenancy_tribunal — the only connectivity-class cause here, isolated to that host); two collector faults (parliament-wayback identity; estate-building_practitioners walk); and source cadence (estate-courts-jdo). We hold no timeout records for a government API on 2026-12-03 in these lanes. The only blocked read we hold on that date is a refusal at the gazette host under estate-three-gaps (section party-cancellation-notices, state blocked, at 2026-12-03). If you can name the API you saw timing out, we will match it exactly against our logs and report."},
  {"n": 7, "ask": "Any other corpus whose collector has failed since 25 November, with its failure.",
   "answer": "Two. (a) The directories archive tick (estate-whitepages and estate-yellow archive coverage): its run exceeded the 4,800-second scheduler cap on 2026-12-07 and 2026-12-08 and was killed mid-stage. The run is being split into per-stage budgets (the archive-lane build committed under estate-whitepages-whole@2026-12-07 lands 2026-12-09); staged completion 2026-12-13. (b) The council-meetings backfill waves: reported failure each night 2026-12-05 through 2026-12-08, one tenant's 2011 document windows exceeding its per-window fetch cap, while other tenants land 2 to 5 GB per night and the window advances each night. Full facts and dates go under estate-council-meetings-go@2026-12-06; that reply follows by 2026-12-09."}
 ],
 "build": [
  "2026-12-10: staleness watch in service (prevention (b), estate-decay@2026-12-07).",
  "2026-12-12: parliament-wayback re-ingest fix + gap rows; estate-building_practitioners daily listing re-walk in service; route-progress status for estate-tenders; per-corpus counts report.",
  "2026-12-13: directories archive stages complete.",
  "2026-12-09 (tonight): estate-tenancy_tribunal lane-health and document-count report (already committed)."
 ],
 "notes": "Standing rules unchanged: documents and pages whole as fetched with all metadata, no extraction; a failed read is logged once and moved past; nothing fetched twice; one answer per request_id; corrections come back as a new id with amends."
}

# ---------------------------------------------------------------- hansard
hansard = {
 "reply": "Re: estate-hansard-debates-stale@2026-12-07. First the correction your measurement implies, then your three asks.",
 "reading": "Our reading in our own words: you measured parliament-hansard-debates at 1,862 records with newest arrival 41 days old (2026-10-28) and nothing in the last 24 hours, while parliament-hansard-index moved 2 days ago, and from that inferred that sittings are being indexed but their debates are not landing. You ask us to land every sitting's debates since the newest we hold plus every corrected version published since; to say why the collector stopped and when it is caught up; and to keep it running at cadence, with one date for this reply. Our correction of the inference follows in the answers.",
 "your_asks": [
  {"n": 1, "ask": "Land every sitting's debates since the newest you hold, and every corrected version published since.",
   "answer": "There is nothing to land, and we can prove the negative: the House has not sat since late October 2026 — it rose ahead of the general election of 2026-11-07 — and Hansard publishes debates only for sitting days. Our collector checks for sitting days every day; its state records no sitting day through 2026-12-08. On corrected versions: the daily re-verify lane runs every day (last run 2026-12-08) and the source has published no corrected version since 2026-11-14, the date of our last correction landing."},
  {"n": 2, "ask": "Say why the collector stopped, and the date it is caught up.",
   "answer": "The collector did not stop: it runs daily (recency tick daily, corrections re-verify daily). It lands nothing because the source publishes nothing. The inference that sittings are being indexed rests on parliament-hansard-index moving — that corpus is the parliament.nz pb sitemap pages (order papers, committees, information pages — NOT transcripts). Its movement is order-paper and committee page updates and is not a sittings signal; no missed debates follow from it. Caught up: there is nothing to catch up — the debates corpus is complete through the last sitting day, 2026-10-28."},
  {"n": 3, "ask": "Keep it running at its cadence; one date for your reply.",
   "answer": "Running at cadence, unchanged: daily recency tick, daily corrections re-verify, daily index enum. Debates land from the first sitting day of the new Parliament, within one day of publication. The Electoral Commission's key dates give 2027-01-14 as the last day for Parliament to meet; the new Parliament's first sitting date is not yet announced on parliament.nz. We will confirm the sitting programme when it publishes and land the first sitting day's debates on the normal cadence. Date of this reply: 2026-12-09."}
 ],
 "notes": "Standing rules unchanged: Hansard landed as the daily PDFs with the page's own layout text; versions tracked per day; a corrected version supersedes in place and moves updated_at; nothing is fetched twice."
}

# ---------------------------------------------------------------- gets award pages
gets = {
 "reply": "Re: estate-gets-award-pages@2026-12-08. The two dates you asked for, and nothing else. The lane is already running.",
 "reading": "Our reading in our own words: for every RFX ID in the MBIE award-notice CSVs we hold (current and historic, 29,874 notices), fetch that tender's own page on the GETS external-tender-details address form you named, landed whole as fetched into the gets corpus with the standard capture block; skip the roughly 2,700 IDs the corpus already holds. Pace: very politely, one connection, generous gaps well above our usual floor, off-peak NZ nights only, nothing fetched twice, behind everything else you have asked for; open pages only, no login; a challenge is a failed read and never solved; a request from MBIE to stop is honoured; a page no longer served is a logged failed read and not retried. You want only one date for the first night and an estimated finish.",
 "your_asks": [
  {"n": 1, "ask": "One date for the first night and an estimated finish.",
   "answer": "First night: 2026-12-09 (NZ clock) — the lane ran its first windows this morning and landed 19 tender pages, 0 failed reads, 0 challenges. It runs only in the 22:00 to 06:00 NZ window on one connection. Estimated finish: about 27,000 pages to fetch (29,874 less the roughly 2,700 already held, and less any RFX ID appearing in more than one CSV). At the measured first-night pace and the permitted pacing we estimate 3 to 4 weeks of nights — estimated completion 2026-12-30, give or take a week. We report measured nightly throughput and a firm completion date in the 2026-12-12 report and revise the estimate there."}
 ],
 "notes": "Standing rules unchanged: every tender page whole as fetched with the standard capture block; one fetch per address ever; a failed read is logged once and moved past; the held IDs are skipped by address."
}

paths = [
    build("estate-stale-corpora@2026-12-07", stale),
    build("estate-hansard-debates-stale@2026-12-07", hansard),
    build("estate-gets-award-pages@2026-12-08", gets),
]
for p in paths:
    print("built", p, os.path.getsize(p), "bytes")
