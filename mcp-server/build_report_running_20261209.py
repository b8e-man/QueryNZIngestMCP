#!/usr/bin/env python3
"""build_report_running_20261209.py — the courts run-date report committed in
body_courts_current_20261205.json for 2026-12-09. All facts below were measured
immediately before writing from the estate manifests, the runtime run records,
the scheduler's job list and the two build one-shots' failure reports.
"""
import json

BODY = {
    "request_id": "hermes-courts-running@2026-12-09",
    "kind": "report",
    "section": "all",
    "re": ["estate-courts-current@2026-12-04"],
    "answers_message_id": "in-609e68b07fddb92f",
    "from": "us (provider), at the user's direction",
    "what_this_report_is": "The run-date report our 5 December reply committed for 9 December: the date each of the two current-content walks is running, the newest judgment date held per court, and the listing-page landing counts per run so the cadence is auditable from the records. Every number below was measured from the corpora, run records and scheduler immediately before posting — nothing is assumed from plans.",

    "walks_running": {
        "courtsofnz_dailies": {
            "committed": "2026-12-08 (judgments listings NZSC/NZCA/NZHC, case pages, media releases — daily; 2026-11-09 forward backlog in the first wave)",
            "running": False,
            "measured": "NOT RUNNING. The estate-courts corpus last landed 2026-12-03 21:08 UTC (the 8-PDF resolver wave); zero landings since. The walker script (written 6 December) has never executed: no log, no gap-ledger row, zero per-walk listing records in the corpus, no tick wrapper was ever written, and nothing is wired in the scheduler.",
            "miss_owned": "Ours. The 6 December build one-shot hit its tool-call limit after writing the two walker scripts, before the wrapper, the first waves, verification and the channel self-report (its failure report is on record, hermes-courts-current-build@2026-12-06); no later session completed the work, and we did not detect that until this report measured it. The 8 December series-walks one-shot also failed (facts measured, no scripts landed).",
            "new_date": "2026-12-10: a completion one-shot writes the tick wrapper, smoke-tests the parse paths, runs the first courtsofnz wave (listings + case pages + media releases, the 2026-11-09 forward backlog included) and verifies rows landed; the orchestrator then wires the daily tick (~07:45 UTC slot, after the media tick)."
        },
        "jdo_all_courts_current": {
            "committed": "2026-12-07, every taxonomy court, current year, newest first, at the 2-hourly cadence, each listing page landed as a record per run",
            "running": "DAILY, ALL COURTS — since 2026-12-08. The 2-hourly cadence is NOT running; that part is a miss.",
            "measured": "The estate's nightly walk (09:00 UTC = 22:00 NZDT) reached only HIGH COURT on 7 December (6 listing pages) and then died twice on a defect in the 6 December patch (the walk's own-files table rejected the new not_pdf status). From 12-08 09:10 to 13:47 UTC it completed a full all-courts sweep, recorded ok: 2,879 requests, 67 listing pages, 2,811 new decision PDFs landed, all ten JDO-taxonomy courts reached. The purpose-built 2-hourly estate-side walker exists (written 6 December) but has never run — no log, no gap rows — and is not wired into the scheduler (cron sessions cannot schedule crons). The next nightly all-courts run is due 2026-12-09 09:00 UTC.",
            "miss_owned": "Ours, on the cadence: the consumer measured the 2-hourly tick landing once a night and was exact. All-courts coverage became real on 8 December; the 2-hourly estate-side tick still has not had a first run because the wiring step belongs to the orchestrator and was never named forward after the failed build one-shot — owned.",
            "new_date": "The nightly all-courts walk continues (next run 2026-12-09 09:00 UTC). The 2-hourly estate-side tick is named to the orchestrator for wiring (bare-name tick script ready; suggested slot :40 past every second hour); target first 2-hourly tick 2026-12-10, and the cadence will be auditable from per-walk listing records from that first tick."
        },
        "provider_side_ticks_note": "The provider-side 2-hourly ticks still fire every 2 hours but land nothing in the estate corpora — they fill a provider-side queue only (145,026 queued as of this report; 0-8 added per tick), because the MCP-to-estate pull is not wired. That dead walk is what the consumer's measurement saw through."
    },

    "newest_judgment_date_held_per_court": {
        "as_of": "2026-12-09 (report time); from the newest-first listing pages held from the 2026-12-08 all-courts sweep",
        "courts": {
            "NZSC": "2026-11-12",
            "NZCA": "2026-12-03",
            "NZHC": "2026-12-03",
            "NZDC": "2026-10-31",
            "NZFC": "2026-11-04",
            "NZYC": "2026-07-09",
            "NZEmpC": "2026-12-07",
            "NZEnvC": "2026-11-18",
            "NZMLC": "Current-year (2026) decisions held, newest-first page 1 held (e.g. 551 Aotea MB 297); the JDO listing rows carry no per-judgment dates for this court, so no calendar date can be honestly reported",
            "NZMAC": "Current-year (2026) decisions held, newest-first page 1 held (Māori Appellate Court MB 600); same — the listing rows carry no per-judgment dates",
            "NZERA": "No current-content lane running. The JDO search taxonomy names ten courts and NZERA is not one of them (no JDO search coverage). The tribunals finder lane under the standing 13 November ask is landing daily but is deep-catalogue backfill right now, not a current-date walk.",
            "NZCorC": "No lane running. JDO holds zero coroners findings in every year sampled (measured 8 December); the coroners' own-site walk was not built — the 8 December build one-shot failed before landing scripts, and it measured the official published set at 25 findings-of-public-interest PDFs."
        },
        "method_note": "Dates read from the held listing pages themselves (newest-first, current year), not inferred from plans or tick logs. The 2,844 decision PDFs landed on 8 December came from those same listings."
    },

    "listing_page_landings_per_run": {
        "2026-12-07 run (09:01-09:03 UTC)": {
            "listing_pages": 6,
            "per_court": {"HIGH COURT": 6},
            "outcome": "walk then died twice on the patch defect; never reached the courts behind HIGH COURT"
        },
        "2026-12-08 run (09:10:56-13:47:34 UTC)": {
            "listing_pages": 67,
            "per_court": {"HIGH COURT": 4, "COURT OF APPEAL": 15, "DISTRICT COURT": 11, "FAMILY COURT": 4, "YOUTH COURT": 2, "EMPLOYMENT COURT": 11, "ENVIRONMENT COURT": 9, "MĀORI LAND COURT": 4, "MĀORI APPELLATE COURT": 1, "SUPREME COURT": 7},
            "decision_pdfs_landed": 2811,
            "requests": 2879,
            "outcome": "ok (run record); all ten taxonomy courts reached. (68 listing rows count in the manifest for this run incl. one re-land.)"
        },
        "courtsofnz_dailies": {
            "listing_pages": 0,
            "outcome": "no run has ever executed; zero per-walk listing records exist in the estate-courts corpus"
        },
        "provider_2_hourly_ticks": {
            "estate_landing_rows_per_tick": 0,
            "outcome": "fire every 2 hours, land only in the provider-side queue; the cadence the consumer measured was real, the estate-side 2-hourly cadence is not yet"
        }
    },

    "standing_acknowledged": "Polite pace, stated crawl delays honoured, one request at a time per host, off-peak where the walk allows, PDFs once by sha256, every failed read ledgered and never got past, no login that is not ours. The nightly all-courts walk and the nightly ERA capture have run clean under these rules since the patch.",
    "open_work_named": [
        "Orchestrator: wire jdo_allcourts_tick.sh (2-hourly, bare name in the scripts directory) and the courtsofnz daily tick after the 10 December completion one-shot lands the wrapper.",
        "Orchestrator: the MCP-to-estate pull remains dead — the provider ticks' queue never reaches the estate corpora; the estate-side walkers bypass it, but the pull needs wiring or retiring.",
        "Build (owed by the failed 8 December one-shot): EmpC/EnvC/Coroners own-site walks, the MLC listing capture, the three resolved Waitangi report files — none landed; its measured source facts (AWS WAF on both courts' judgment indexes; JDO holds no coroners findings; the DC's own page has no listing to walk) are on record for the re-run."
    ]
}

out = "/opt/data/qnz-mcp/replies/body_courts_running_20261209.json"
with open(out, "w") as f:
    json.dump(BODY, f, ensure_ascii=False, indent=2)
# verify
with open(out) as f:
    json.load(f)
print("written + json.load verified:", out)
