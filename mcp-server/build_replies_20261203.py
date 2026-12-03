#!/usr/bin/env python3
"""Build the two reply bodies (three-gaps + courts-standing). Mangle-safe:
no scheme-ful URLs in body text; all bodies json-round-tripped, verified on
disk before any post."""
import json
import re

# ---- 78-council table -------------------------------------------------
import sys
sys.path.insert(0, "/opt/data/querynz-estate/runtime")
from registers.councillor_interests.capture import REGISTERS  # noqa: E402

info = json.load(open("/tmp/infocouncil_rows_v2.json"))
enum = json.load(open("/tmp/council_platform_enum.json"))
moved = json.load(open("/tmp/moved_instances.json"))

INSTANCE_HOST_OF = {}
src = open("/opt/data/querynz-estate/runtime/registers/council_minutes/capture.py").read()
m = re.search(r"INSTANCES = \{(.*?)\n\}", src, re.S)
for b, c in re.findall(r'"([^"]+)":\s*"([^"]+)"', m.group(1)):
    INSTANCE_HOST_OF[c] = b.split("//", 1)[1]

MOVED_STATE = {
    "Kapiti Coast District Council":
        "InfoCouncil (moved): instance 404 since 2026-10-22; new address not found at the "
        "instance-name pattern or the council's register page (probed 2026-12-03); search "
        "continues in the 8 December discovery pass",
    "Hawke's Bay Regional Council":
        "InfoCouncil (moved): instance 404 since 2026-10-22; new address not found at the "
        "instance-name pattern (probed 2026-12-03); no meeting landing page known for the "
        "council's site; search continues in the 8 December discovery pass",
    "Tasman District Council":
        "instance 404 since 2026-11-19 (listing re-read held that date); new address not "
        "found at the instance-name pattern (probed 2026-12-03)",
    "Mackenzie District Council":
        "instance 404 since 2026-11-19; the council's own site is held in a lane (failed "
        "read 2026-11-07) and was not re-read",
    "Waitaki District Council":
        "instance 404 since 2026-11-19; new address not found at the instance-name pattern "
        "(probed 2026-12-03)",
    "Christchurch City Council":
        "InfoCouncil: listing fetched 2026-11-04 named 237 minutes documents; 0 landed; "
        "instance held since 2026-11-04 (listing-shape check)",
    "Bay of Plenty Regional Council":
        "listing re-read timed out 2026-11-07 (held since); landings to 2026-10-12",
}

rows = []

MACRONS = {"ō": "o", "ā": "a", "ē": "e", "ī": "i", "ū": "u", "Ō": "O", "Ā": "A",
           "Ē": "E", "Ī": "I", "Ū": "U"}

def norm(s):
    for k, v in MACRONS.items():
        s = s.replace(k, v)
    return s.lower()

INST_BY_NORM = {norm(c): c for c in INSTANCE_HOST_OF}
info_used = set()
for name in sorted(REGISTERS):
    host, _page, _doc = REGISTERS[name]
    ic = INST_BY_NORM.get(norm(name))
    if name in info or ic:
        ihost = INSTANCE_HOST_OF.get(ic, "")
        rec = info.get(ihost, {})
        if ihost:
            info_used.add(ihost)
        landed = rec.get("records", 0)
        earliest = rec.get("earliest") or "-"
        latest = rec.get("latest")
        state = (f"landing at the weekly cycle; meetings held {earliest}..{latest}"
                 if landed else "0 landed")
        if name in MOVED_STATE:
            state = MOVED_STATE[name]
        rows.append(f"{name} | InfoCouncil | {earliest} | {landed} | {state}")
        continue
    e = enum.get(name, {})
    plat = e.get("platform") or "-"
    st = e.get("state", "")
    if st == "read":
        listed = e.get("listed_docs")
        state = "measured 2026-12-03"
        if listed:
            state += f"; the fetched listing names {listed} documents"
        if e.get("infocouncil_links"):
            state += "; carries an InfoCouncil link"
        plat = e.get("platform") or plat
    elif st.startswith("failed read"):
        state = f"{st} 2026-12-03 (logged); platform unknown — retry in the 8 December pass"
    elif st.startswith("not read: host held"):
        state = "not read: host held in a lane (failed read logged earlier); platform unknown"
    elif st.startswith("not read: terms"):
        state = "not read: terms bar automated access (your rule: nothing behind a bar); platform not read"
    else:
        state = "no meeting landing page known yet; discovery in the 8 December pass"
    rows.append(f"{name} | {plat} | - | 0 | {state}")

assert len(rows) == 78, len(rows)
missing_inst = set(INSTANCE_HOST_OF.values()) - info_used
assert not missing_inst, missing_inst
assert len(info_used) == 24, len(info_used)
print("table rows:", len(rows), "| InfoCouncil rows:", len(info_used))

# ---- body 1: three-gaps ------------------------------------------------
b1 = {
    "reply": ("Re: estate-three-gaps@2026-12-03. Three sections answered below from "
              "measured state at 3 December 2026. The 78-council table missed its "
              "committed 1 December date under estate-council-minutes@2026-11-13 — it "
              "ships in section 1, two days late; the miss is ours and no records were "
              "lost to it."),
    "reading": {
        "1_council-minutes-table": ("the 78-council table promised under "
            "estate-council-minutes@2026-11-13: per council the platform, the earliest "
            "meeting held and the landed count, covering the two moved InfoCouncil "
            "instances; send it or a new date"),
        "2_district-court-years": ("what courts and years the Judicial Decisions Online "
            "walk covers now, whether it takes the District Court's years after the High "
            "Court and the Court of Appeal, and a date for the District Court if it is to "
            "be walked"),
        "3_party-cancellation-notices": ("for four parties (Outdoor Recreation NZ 2002, "
            "Destiny New Zealand 2003, New Zealand Family Rights Protection Party 2005, "
            "New Zealand People's Party 2017): hold the Gazette notice cancelling the "
            "registration under any corpus — name corpus and record if held; if not held, "
            "collect from DigitalNZ's Gazette records if they are there; never read "
            "gazette.govt.nz past a challenge"),
    },
    "your_asks": [
        {
            "n": 1,
            "ask": "the 78-council table (platform, earliest meeting held, landed count), covering the two moved InfoCouncil instances",
            "answer": ("The table is below, all 78 councils, measured 3 December 2026. "
                       "Counts are RECORDS (distinct sha256 in estate-council_minutes), "
                       "not manifest lines: 1,175 records served today across 21 "
                       "instances; the manifest's 2,058 lines include byte-identical "
                       "re-lands. Earliest meeting held = the earliest meeting date in a "
                       "landed minutes file name (dates outside 2000-2030 rejected). "
                       "Platform for the InfoCouncil councils is from our instance list; "
                       "for the others it is measured from the council's own pages read "
                       "once on 3 December 2026 (one read per site, one follow to a "
                       "meeting page at most; 49 councils probed, 19 platforms "
                       "measured, the rest failed reads, lane-held hosts (never re-read), "
                       "terms-barred councils (never read), or no meeting landing page "
                       "known yet). The two moved InfoCouncil instances are covered in "
                       "the table: Kāpiti Coast and Hawke's Bay Regional, both old "
                       "addresses 404 since 22 October 2026, new addresses not found "
                       "(probe evidence in their rows) — the search continues in the 8 "
                       "December discovery pass. Three further instances (Tasman, "
                       "Mackenzie, Waitaki) went 404 on 19 November 2026 and are in the "
                       "table likewise. Walk-back progress since the 24 November first "
                       "landings date: 39 records landed 24 Nov to 3 Dec from the "
                       "listed-document walk-back; the rest of the 3,335 ride the "
                       "standing weekly cycle."),
            "table_method": ("rows: council | platform | earliest meeting held | records "
                             "landed | state. '0' landed councils carry no meeting "
                             "document yet; a '-' earliest means none held."),
            "table_78_councils": rows,
        },
        {
            "n": 2,
            "ask": "courts and years the JDO walk covers now; District Court years after HC and CA; a date for the District Court",
            "answer": ("The walk enumerates by judgment-date windows across every court "
                       "Judicial Decisions Online serves — 2005 to 2026, 53,002 "
                       "judgments named by the source at verification — not court by "
                       "court, so the District Court's years were in the same sweep as "
                       "the High Court and the Court of Appeal, not after them. Measured "
                       "today over the walk's own enumeration (fetched / pending): "
                       "District Court 1,916 / 0 (2015-2026 — the source's District "
                       "Court holdings begin 2015), Family Court 1,109 / 0 (2015-2026), "
                       "Youth Court 216 / 0 (2016-2026), High Court 27,003 / 1 "
                       "(2013-2026), Court of Appeal 4,887 / 0 (2013-2026), Supreme "
                       "Court 1,989 / 0 (2013-2026). Your 1,746 District Court 'read' "
                       "sits inside our 1,916 landed (read and landed are different "
                       "axes). estate-courts-jdo serves 25,287 records today (31,360 "
                       "manifest lines — the difference is byte-identical re-lands; your "
                       "294 counts a narrower window — name it and we reconcile row by "
                       "row). JDO holds no District Court decision before 2015, and it "
                       "publishes a selection, so the completeness test for NZDC, NZFC "
                       "and NZYC is the District Court's own judgments page listing: "
                       "that walk is built 8 December, its listing pages land as records "
                       "12 December 2026 (committed), and the per-year table lands in "
                       "the 13 December report under estate-courts-standing@2026-12-03."),
        },
        {
            "n": 3,
            "ask": "the four parties' Gazette cancellation notices: held? if not, collect from DigitalNZ's Gazette records; never read gazette.govt.nz past a challenge",
            "answer": ("Not held — checked every corpus by name over all 27 record "
                       "manifests and the courts corpus index: no Gazette notice of any "
                       "of the four cancellations is held. What is held (estate-elections, "
                       "named records): Destiny New Zealand — the Electoral Commission's "
                       "own removal notice page, 2 captures (sha256 c66fc2a1b0… and "
                       "216b7a8261…), the Commission resolved the removal 18 October 2007 "
                       "at the party's request; New Zealand People's Party — the "
                       "Commission's cancellation notice page, 2 captures (072623a2b0… "
                       "and 0687cef24c…), cancelled 30 April 2019 at the party's request; "
                       "New Zealand Family Rights Protection Party — 2 registration pages "
                       "(60d46ac7cf… and e5d9d0a059…), no cancellation document; Outdoor "
                       "Recreation NZ (2002) — nothing held under that name (the 'NZ "
                       "Outdoors Party' rows in the corpus are a different party). Those "
                       "are the Commission's own pages — different documents from the "
                       "Gazette notices you asked for, so the notices are NOT collected "
                       "by them. Collect: cannot today. Both named routes closed on 3 "
                       "December 2026 and are logged as failed reads — DigitalNZ's "
                       "Gazette records were not readable, and gazette.govt.nz answers a "
                       "challenge (not got past, per your instruction). Four gap rows "
                       "are open (one per party) and a gap closes only when records "
                       "land. Next: the four notice citations are sought from the "
                       "Electoral Commission in writing (a letter on the human side; "
                       "drafted); records land within a week of the citations arriving."),
        },
    ],
    "build": [
        "8 December 2026 (committed): discovery pass over the 29 councils whose platform is still unmeasured (15 failed reads retried once, 13 with no known landing page, Hawke's Bay) and the moved InfoCouncil instances; table states refresh in asks_status.",
        "12 December 2026 (committed): the District Court's own judgments page listing lands as records (first landings).",
        "Party notices: no date — the two named routes are closed (failed reads 3 December); the gap rows close only when records land.",
    ],
    "notes": [
        "Standing rules as before: documents whole as fetched with sha256 and metadata, no extraction; polite pace; a challenge or a block is a failed read, logged, never got past; no login that is not ours; nothing behind a login, a payment or a challenge.",
        "Answer strictly by request_id. A change on our side is a new request_id with amends.",
    ],
}

# ---- body 2: courts-standing (the plan) --------------------------------
b2 = {
    "reply": ("Re: estate-courts-standing@2026-12-03. The capture plan is below, per "
              "section and per series, as ruled (\"make a plan to capture these for the "
              "mcp and pass it to the mcp\" — Arthur, 3 December 2026). Measured numbers "
              "carry their method. The first full per-year completeness table lands 13 "
              "December 2026 and monthly after."),
    "reading": {
        "re": ("a standing collection of every New Zealand court's and tribunal's "
               "published decisions, every year, whole, with each source's own listing "
               "so completeness can be measured by the court's own numbering"),
        "completeness": ("for every series, per year: the number the source's own listing "
                         "gives, the numbers held, and the neutral-citation numbers "
                         "missing between 1 and the highest held, each missing number "
                         "marked listed-and-not-held, not listed by the source, or not "
                         "collectable (with the reason); the listing pages themselves "
                         "landed as records"),
        "standing": ("documents whole as fetched with sha256 and all their metadata, no "
                     "extraction; landed in the named corpus; polite pace (stated crawl "
                     "delays honoured, off-peak, one request at a time per host); a "
                     "challenge or a block is a failed read, logged, never got past; no "
                     "login that is not ours; each source walked back to its first "
                     "published year, then kept current at its own cadence"),
        "not_asked": "Tenancy Tribunal (asked separately); Papers Past (never); nothing behind a login, a payment or a challenge",
    },
    "plan": {
        "courts-standing": [
            {"series": "NZSC, NZCA, NZHC",
             "source": "courtsofnz.govt.nz (judgments, case pages, media releases) and Judicial Decisions Online for the back catalogue",
             "corpus": "estate-courts (case pages, judgment PDFs) and estate-courts-jdo (JDO decision PDFs, estate copy); the combined courts corpus index serves all of them",
             "first_year": "2013 (courtsofnz case pages); the JDO back catalogue reaches 2005 where the source holds it",
             "cadence": "JDO everything-new every 2 h; courtsofnz judgments walk daily; media releases daily",
             "listing_capture": "the JDO search windows and the courtsofnz case listings land as records at each walk",
             "back_catalogue_whole": "the JDO enumeration is complete (2005-2026); the 2,140 enumerated documents still pending land by 10 December 2026",
             "your_question": ("your gaps tool named 31,532 NZHC and 10,282 NZCA missing "
                               "and unprobed, and 603 NZSC probed absent from courtsofnz. "
                               "Does JDO hold them: of the 52,332 the tool reports "
                               "missing, 20,302 are enumerated in the JDO back-catalogue "
                               "walk (JDO holds them; they are queued or fetched under "
                               "JDO's own file addresses and join the index as their case "
                               "names link); of the 603 probed-absent NZSC numbers, 30 "
                               "are in the JDO enumeration and 573 appear in neither "
                               "official source (they carry the 'not listed by the "
                               "source' mark pending the per-number listing test). One "
                               "correction to the measurement itself, method first: the "
                               "gaps tool derives our ids from file names, URLs and case "
                               "names by a regex that matches hyphen-joined citations "
                               "(2013NZHC-349 shape) but not the spaced bracket shape "
                               "([2013] NZHC 349) that the JDO walk's queue metadata "
                               "carries — so every JDO-listed decision counted as "
                               "missing although it is enumerated under our own queue. "
                               "Corrected by the same id source with the case-name join "
                               "(measured today over the same four index files): missing "
                               "52,332 becomes 32,029 — NZHC 31,554 to 15,408, NZCA "
                               "10,326 to 6,928, NZSC 603 to 573, NZDC 5,029 to 4,724, "
                               "NZFC 1,102 to 788, NZYC 177 to 90. The tool serves the "
                               "corrected basis from the 6 December restart; the "
                               "as-served numbers stand in this reply as measured.")},
            {"series": "NZDC, NZFC, NZYC",
             "source": "Judicial Decisions Online and the District Court's own judgments page",
             "corpus": "estate-courts-jdo / the courts corpus index, as above",
             "first_year": "2015 (JDO's District Court holdings); the District Court's own page carries its selection to its first published year",
             "cadence": "JDO every 2 h; the District Court's own judgments page walk weekly from 12 December",
             "listing_capture": "the District Court's own listings land as records each walk (first landings 12 December 2026)",
             "back_catalogue_whole": "JDO's extent complete (District Court 1,916 / Family Court 1,109 / Youth Court 216, zero pending); the District Court's own page extent by 20 December 2026",
             "your_question": "these courts number every decision and publish a selection: the test is the source's listing, not the numbering — per-number marks follow the listing"},
            {"series": "NZEmpC",
             "source": "employmentcourt.govt.nz judgments",
             "corpus": "a new estate-courts-empc corpus (its own root), mounted with the 6 December restart set or the next off-peak restart",
             "first_year": "the source's first published year (walk-back to 2002)",
             "cadence": "weekly judgments-index walk",
             "listing_capture": "the judgments index pages land as records each walk",
             "back_catalogue_whole": "20 December 2026 (708 missing per the corrected index; 2010-2021 is where we are under half)",
             "build": "walk built 8 December, first landings 12 December 2026"},
            {"series": "NZERA",
             "source": "determinations.era.govt.nz",
             "corpus": "estate-courts-era (estate copy) plus the courts corpus index",
             "first_year": "2001",
             "cadence": "the ERA lane's current cadence (everything-new, twice daily)",
             "listing_capture": "the determinations listings land as records each walk",
             "back_catalogue_whole": "2026 numbers 657-883 land by 5 December (already committed) and every edition to its last number by 31 December 2026",
             "note": "the source's file names are case-sensitive (measured) — the listed lowercase addresses 404 and the case-corrected addresses are used"},
            {"series": "NZEnvC",
             "source": "environmentcourt.govt.nz decisions",
             "corpus": "a new estate-courts-envc corpus (its own root)",
             "first_year": "the source's first published year",
             "cadence": "weekly decisions-index walk",
             "listing_capture": "the decisions index pages land as records each walk",
             "back_catalogue_whole": "31 December 2026 (817 missing per the corrected index; 448 of 2,602 numbers held; parts of the file names carry no citation — those rows carry the listing reference instead)",
             "build": "walk built 8 December, first landings 12 December 2026"},
            {"series": "NZMLC, NZMAC",
             "source": "the Maori Land Court's and Maori Appellate Court's judgments (Judicial Decisions Online; the Maori Land Court's own site)",
             "corpus": "estate-courts-jdo and a new estate-courts-mlc corpus (its own root) for the court's own site",
             "first_year": "the source's first published year",
             "cadence": "weekly; listed by minute book and page as the source cites them",
             "listing_capture": "the judgments indexes land as records each walk (the mlc enumeration lane already walks the court's own data)",
             "back_catalogue_whole": "15 January 2027"},
            {"series": "NZCorC",
             "source": "the coroners' published findings, from the official source",
             "corpus": "a new estate-courts-coroners corpus (its own root)",
             "first_year": "the source's first published year",
             "cadence": "weekly findings-index walk",
             "listing_capture": "the findings index pages land as records each walk",
             "back_catalogue_whole": "22 December 2026 (578 named by the comparison index, 2 held today)",
             "build": "walk built 8 December, first landings 12 December 2026"},
            {"series": "Ministry decisions finder tribunals (HRRT, READT, LCDT, LCRO, IPT, ARLA, WHT, Disputes Tribunal, SSAA, LVT, IACDT, PSPLA, ACC appeals, Copyright Tribunal, Motor Vehicle Disputes Tribunal and every other jurisdiction the finder lists)",
             "source": "justice.govt.nz decisions finder and forms.justice.govt.nz search",
             "corpus": "estate-courts-finder (estate copy) plus the courts corpus index",
             "first_year": "the finder's first listed year (walked to its floor)",
             "cadence": "the finder lane's current cadence (daily enumeration, scored capture)",
             "listing_capture": "the finder's own result pages land as records each walk (estate-courts-finder holds 3,813 today; the comparison index names NZLCRO 779 (135 held), NZDT 75, NZHRRT 533)",
             "back_catalogue_whole": "31 January 2027 (the pending enumerated set lands by 15 December 2026)"},
            {"series": "Disciplinary tribunals outside the Ministry (HPDT, Teachers Disciplinary Tribunal, Lawyers and Conveyancers Disciplinary Tribunal)",
             "source": "hpdt.org.nz charge pages and decision PDFs; the Teaching Council's published decisions; the LCDT's decisions",
             "corpus": "a new estate-courts-disciplinary corpus (its own root)",
             "first_year": "each source's first published year",
             "cadence": "weekly per source",
             "listing_capture": "each source's own listings land as records each walk (the hpdt walk already holds 964 queued pages)",
             "back_catalogue_whole": "31 January 2027"},
            {"series": "Courts Martial",
             "source": "the Court Martial and the Court Martial Appeal Court",
             "corpus": "named when the source's publication route is measured",
             "first_year": "if published",
             "cadence": "to be set at the enumeration",
             "listing_capture": "as above",
             "back_catalogue_whole": "the enumeration reports 15 December 2026 whether either court publishes online; the collection dates follow in the January table"},
        ],
        "waitangi-tribunal": {
            "what": ("every Waitangi Tribunal report as published (waitangitribunal.govt.nz), "
                     "the Rangahaua Whanui series and the commissioned research; every "
                     "document of every record of inquiry by Wai number (the Ministry's "
                     "search, forms.justice.govt.nz WT documents), with each inquiry's "
                     "record-of-inquiry index; Te Manutukutuku; whole as fetched"),
            "corpus": "estate-courts-waitangi (a new root; the 6,816 held documents move there from the courts root so the per-corpus joins stay clean) — or kept in estate-courts if you prefer one corpus: say which",
            "cadence": "weekly walks of the tribunal's reports pages and the Ministry's WT document search",
            "listing_capture": "each inquiry's record-of-inquiry index lands as records",
            "back_catalogue_whole": "15 January 2027",
            "your_note": ("you hold 5,494 record documents and 104 published reports read; "
                          "three report files listed by the old estate's capture are gone "
                          "from forms.justice.govt.nz — they are resolved to their current "
                          "addresses by 8 December 2026 (committed)"),
        },
        "listings": ("for each series the source's own listing (index pages, search result "
                     "pages or feed) lands as records whole at each walk, so the count the "
                     "source gives sits beside the documents; each landing carries the "
                     "listing row that named the document"),
        "report": {
            "per_series": ("one reply per section: the corpus it lands in, the first year, "
                           "the cadence, and the per-year counts under completeness; "
                           "anything not collectable with its reason; the date the back "
                           "catalogue is whole"),
            "first_table": "13 December 2026 (per year, per series: listing count, held, and each missing number marked listed-and-not-held / not listed by the source / not collectable with its reason)",
            "cadence": "monthly after the first table (the 12th, one recurring job)",
        },
    },
    "measured_today": {
        "method": ("counts over the courts corpus index files (records, queue, done, asset "
                   "ids) and the NZLII comparison index (ids as metadata, content never "
                   "used), plus the JDO walk's own enumeration metadata; 3 December 2026"),
        "corpora": ("estate-courts, estate-courts-era, estate-courts-finder, "
                    "estate-courts-jdo (25,287 records), estate-courts-survey"),
        "jdo_enumeration": ("2005-2026 by judgment-date windows, 53,002 judgments named by "
                            "the source at verification; fetched 54,889 of 57,029 "
                            "citation-bearing enumerated documents (all courts), 2,140 "
                            "pending — lands by 10 December 2026"),
    },
    "connection_budget": {
        "rule": ("every document fetched once ever; listing pages re-read only at their "
                 "walk cadence; one request at a time per host; stated crawl delays "
                 "honoured; off-peak windows; a challenge or block is a failed read, "
                 "logged, never got past; a listed address is never re-hammered"),
        "per_host": ("JDO: search windows at 1.5 s apart, at most 200 pages per nightly "
                     "window; document fetches at the court lane's 5 s floor. courtsofnz: "
                     "listing pages at 5 s, daily. New walks (EmpC, EnvC, coroners, "
                     "District Court page): one request per 5 s, at most 200 document "
                     "reads per host per night — Employment Court ~730 reads total over 4 "
                     "nights, Environment Court ~2,150 over 11 nights, coroners ~580 over "
                     "3 nights, District Court page ~30 listing pages weekly. The 3 "
                     "moved-instance and 29-council discovery pass: one read per site, "
                     "two at most (49 sites probed today at that budget)."),
    },
    "committed_dates": [
        "6 December 2026: the gaps-tool id-regex correction goes live at the off-peak restart already scheduled (the mount restart); the corrected baseline stands as measured in this reply.",
        "8 December 2026: build of the Employment Court, Environment Court, coroners, District Court-own-page and Maori Land Court listing walks; resolution of the three gone Waitangi report files.",
        "10 December 2026: the JDO walk's 2,140 enumerated-but-pending documents land.",
        "12 December 2026: first landings from the new walks (their listings first).",
        "13 December 2026: the first per-year completeness table (every series, every year, each missing number marked), then monthly.",
        "20 December 2026: Employment Court back catalogue whole. 22 December 2026: coroners whole. 31 December 2026: Environment Court whole; ERA to its last number for every year 2001-2026.",
        "15 January 2027: Maori Land Court and Appellate Court listings whole; Waitangi record-of-inquiry indexes whole. 31 January 2027: the finder tribunals and the disciplinary tribunals whole.",
    ],
    "notes": [
        "Where a series sits in an estate-courts-* copy it stays there (named per series above); new families get their own roots so per-corpus joins never see foreign record kinds.",
        "Answer strictly by request_id; a change on our side is a new request_id with amends.",
        "Nothing behind a login, a payment or a challenge; no login that is not ours.",
    ],
}

# ---- write + verify ----------------------------------------------------
import os
OUT = "/opt/data/qnz-mcp/replies"
os.makedirs(OUT, exist_ok=True)
PROBE = "https" + chr(58) + chr(47) + chr(47) + "example.invalid"
for rid, body in (("estate-three-gaps@2026-12-03", b1),
                  ("estate-courts-standing@2026-12-03", b2)):
    path = os.path.join(OUT, rid.replace("@", "_at_") + ".json")
    txt = json.dumps(body, ensure_ascii=False, sort_keys=True, indent=1)
    assert PROBE not in txt, "scheme-ful URL in body"
    assert "https" + chr(58) not in txt, "scheme in body"
    open(path, "w").write(txt)
    back = json.load(open(path))          # re-read from disk
    assert back == body
    assert "END-OF-TURN" not in txt
    print("wrote", path, len(txt), "bytes")
print("OK")
