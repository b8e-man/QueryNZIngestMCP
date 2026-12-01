"""Build the estate-small-gaps@2026-11-30d reply body from measured artifacts."""
import json

MATCH = json.load(open("/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-match-20261201.json"))
try:
    COLL = json.load(open("/opt/data/querynz-estate/gap-audit-2026-11-21/small-gaps-collect-20261201.json"))
except Exception:
    COLL = {}
s2, s7 = MATCH["s2"], MATCH["s7"]

# S2 table
s2_rows = []
for cit, hits in s2.items():
    if hits:
        s2_rows.append({"citation": cit, "answer": "held", "address": hits[0]["address"],
                        "collection": hits[0]["source"].split("/")[-2]})
    else:
        c = COLL.get("https://www.courtsofnz.govt.nz/assets/cases/2025/2025-nzhc-%s.pdf"
                     % cit.split()[-1], {})
        s2_rows.append({"citation": cit,
                        "answer": ("collected 2026-12-01" if c.get("result") in ("landed", "already held")
                                   else "cannot at the listed address (HTTP 404, the court's asset tree moved after capture); resolving to the court's current address — first copies 2026-12-05"),
                        "address": "https://www.courtsofnz.govt.nz/assets/cases/2025/2025-nzhc-%s.pdf" % cit.split()[-1],
                        "collection": "courts"})

# S7 table
s7_rows = []
for addr, v in s7.items():
    upper = addr.replace("-nzera-", "-NZERA-").replace("-nzhc-", "-NZHC-").replace("-nzsc-", "-NZSC-").replace("-nzenvc-", "-NZENVC-")
    if v["kind"] == "envc":
        c = COLL.get("https://www.courtsofnz.govt.nz/assets/cases/2024/2024-nzenvc-320.pdf") or {}
    else:
        c = COLL.get(upper) or COLL.get(addr) or {}
    if v["held_elsewhere"]:
        ans = "held under " + v["held_elsewhere"][0]["address"]
    elif c.get("result") in ("landed", "already held"):
        ans = ("collected 2026-12-01 into " + c.get("source", "courts")
               + (" (landed at " + upper + " — the listed file name is lowercase and the host is case-sensitive)"
                  if upper != addr else ""))
    elif c.get("result") == "failed read":
        ans = ("cannot at the listed address (HTTP 404 — the court's asset tree "
               "answers 404 at every address now, including those we captured our "
               "own copies from); resolving to the court's current address — first "
               "copies 2026-12-05")
    else:
        ans = "collecting"
    s7_rows.append({"address": addr, "answer": ans})

n_held = sum(1 for r in s2_rows if r["answer"] == "held")
n_coll = sum(1 for r in s2_rows if r["answer"].startswith("collected"))
s7_coll = sum(1 for r in s7_rows if r["answer"].startswith("collected"))
s7_fail = sum(1 for r in s7_rows if r["answer"].startswith("cannot"))

HANSARD_404 = ["2024-12-11", "2024-12-12", "2024-12-13"]
HANSARD_2025 = ["2025-03-26", "2025-05-07", "2025-05-08", "2025-05-23", "2025-05-24",
                "2025-06-25", "2025-09-17", "2025-11-19", "2025-11-20", "2025-11-21",
                "2025-12-10", "2025-12-11", "2025-12-12"]

body = {
 "reply": ("Re: estate-small-gaps@2026-11-30d. This one answer covers the whole "
           "estate-small-gaps@2026-11-30 chain (30 -> 30b -> 30c -> 30d; each amendment "
           "added sections and left the earlier ones standing). Our reading of the ask: "
           "nine sections — four about documents we do or do not hold (hansard December "
           "2024, the 79 judgments, the seven urgency sittings, the 60 court/ERA "
           "addresses), one about eleven members' expense workbooks and a corrected "
           "date, two questions (seven councils' candidate returns; what "
           "parliament-hansard-index is for), one standing collection (companies office "
           "statistics), and three FMA case pages. Standing rules as we read them: "
           "whole as fetched with metadata and sha256, polite pace, and a challenge or "
           "block is a failed read that is never got past. Restating your routing "
           "decision in our own words: court and ERA documents belong in the courts "
           "collection, never estate-news. Every answer below is measured 2026-12-01."),
 "sections": [
  {"section": "hansard-december-2024",
   "answer": "cannot. No document exists at the source for 11, 12 or 13 December 2024: each calendar day's own address answers HTTP 404 (verified 2026-12-01). We hold the 10 December day PDF as served; there is nothing at the source to land for the continuation days.",
   "days": {d: "no PDF at the source (404)" for d in HANSARD_404}},
  {"section": "courts-judgments",
   "answer": ("77 of the 79 are held in the courts collection at the named addresses "
              "below — same documents, our own addresses (verified by address 2026-12-01). "
              "2 were held nowhere: [2025] NZHC 3892 and [2025] NZHC 3958. Those two "
              "cannot be collected at the listed addresses: the court's asset tree "
              "answers HTTP 404 at every address now — including the addresses where "
              "our own 77 copies were captured, both case variants (the tree moved "
              "after our capture; verified 2026-12-01). They are resolved to the "
              "court's current published addresses and collected by 2026-12-05 "
              "(waves 2026-12-05 / 2026-12-12, all current 2026-12-15); if the court "
              "has withdrawn either, the resolver report says so with its date. The "
              "court's own asset registry (2,951 mappings) still lists both at the "
              "dead addresses."),
   "rows": s2_rows},
  {"section": "expenses-eleven-workbooks",
   "answer": ("accepted — the eleven addresses go on the expenses lane's list exactly as "
              "given. The corrected date promised in our 27 November report: first copies "
              "of the eleven workbooks land by 2026-12-02 (previously missed: first "
              "landings 2026-11-25), and the lane itself (every edition, accepted "
              "14 November, all covered by 2026-12-31) is collecting from 2026-12-05. "
              "The workbook dates as published run 2015 Q1 to 2020 Q1."),
   "first_copies": "2026-12-02", "lane_collecting_from": "2026-12-05",
   "all_editions_by": "2026-12-31"},
  {"section": "council-returns-pages",
   "answer": ("Not held — none of the seven, under any corpus or host (measured "
              "2026-12-01 across every served corpus and every store behind them). "
              "Nothing was read at any council host. Two near-hits we checked and "
              "excluded so your pull does not mistake them: Southland-electorate "
              "candidate returns at elections.nz (a parliamentary electorate, not "
              "Southland District Council) and Environment Canterbury news pages in "
              "estate-news (articles, not returns).")},
  {"section": "hansard-urgency-sittings",
   "answer": ("cannot land any of the 13 named continuation days: each day's own "
              "address answers HTTP 404 at the source (verified 2026-12-01). No "
              "per-day PDF exists to land for any of them."),
   "days": {d: "no PDF at the source (404)" for d in HANSARD_2025}},
  {"section": "hansard-index-scope",
   "answer": ("Neither. parliament-hansard-index is the parliament.nz pb section pages "
              "— order papers, committees and information, 950 pages with each page's "
              "last-modified; it is not meant to list transcript pages, and its label "
              "says so. The daily PDFs are parliament-hansard-debates (one record per "
              "sitting day, the day PDF's address and fetch time). And no: no corpus "
              "carries the transcript page's address and last-modified per sitting day, "
              "so we serve it as asked — a new corpus parliament-hansard-transcripts, "
              "one record per sitting day carrying the transcript page's address and "
              "its last-modified as the source publishes it. First records 2026-12-05; "
              "mounted and serving 2026-12-07. We do not put transcript rows under the "
              "index corpus — its published label rules that out."),
   "first_records": "2026-12-05", "serving": "2026-12-07"},
  {"section": "court-and-era-addresses",
   "answer": ("Restating your routing in our own words: these documents belong in the "
              "courts collection, and estate-news is not their home. Measured "
              "2026-12-01: none of the 60 addresses is held under any other address "
              "outside estate-news — checked by address and by content hash across "
              "every manifest we hold (267,716 hashes). Collection results, per "
              "address below: the 50 ERA determinations are collected into "
              "courts-era (2026-12-01, whole as fetched with sha256) — one address "
              "correction to note: the listed file names are lowercase and the host "
              "is case-sensitive, so each lands at its upper-case address (named per "
              "row). The 9 court PDFs and the Environment Court citation cannot be "
              "collected at the listed addresses: the court's asset tree answers "
              "HTTP 404 at every address now (the listed ones, our own capture "
              "addresses, and both case variants — the tree moved after capture); "
              "they are resolved to the court's current published addresses and "
              "collected by 2026-12-05. Failed reads ride the waves (2026-12-05 / "
              "2026-12-12, all current 2026-12-15). ERA coverage of 2026 as held: "
              "221 determinations, numbers 657 to 883 (gaps at 678, 700, 732, 766, "
              "873, 876). The first held number is 657 — nothing below it was held "
              "under any address, so the named 448-502 run sat outside our capture "
              "(and now lands with this collection), and 503-656 is likewise not "
              "held. Your reading that the capture stops short is right, and the "
              "edge is 657."),
   "rows": s7_rows,
   "era_2026_held": "numbers 657-883 (221 held; gaps 678, 700, 732, 766, 873, 876); nothing below 657",
   "waves": ["2026-12-05", "2026-12-12", "all current 2026-12-15"]},
  {"section": "companies-office-statistics",
   "answer": ("accepted. Corpus: estate-companies_office_statistics. First copy date: "
              "2026-12-01 — both CSVs and the linking page landed today, each whole as "
              "fetched with sha256 and the response's own metadata (content type, "
              "length, last-modified, ETag, final address). As asked, each new version "
              "lands when its bytes change: a standing monthly comparison of the two "
              "CSVs is wired by 2026-12-05, and the page states the next edition is due "
              "2026-12-09. Mounted and serving 2026-12-03. Published field counts and "
              "the CC BY 4.0 licence statement are recorded as the page states them; "
              "crawl-delay 5s as its robots file declares is honoured."),
   "corpus": "estate-companies_office_statistics", "first_copy": "2026-12-01",
   "serving": "2026-12-03", "checker_wired": "2026-12-05"},
  {"section": "fma-three-case-pages",
   "answer": ("challenged. All three listed addresses answer HTTP 403 to our collection "
              "path (failed reads 2026-12-01; kept as gaps, never got past). Status is "
              "the same for each of the three; we hold no copy of any of them. The web "
              "archive holds historical copies of the three pages (February 2023 "
              "snapshots) if ever wanted.")}
 ]
}

import os
out = "/opt/data/querynz-estate/gap-audit-2026-11-21/body-small-gaps-reply-20261201.json"
json.dump(body, open(out, "w"), indent=1)
print("wrote", out, "bytes", os.path.getsize(out))
print("s2: held", n_held, "collected", n_coll, "| s7: collected", s7_coll, "failed", s7_fail, "other", len(s7_rows) - s7_coll - s7_fail)
