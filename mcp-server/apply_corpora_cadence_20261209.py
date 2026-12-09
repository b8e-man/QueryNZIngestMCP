#!/usr/bin/env python3
"""Apply the 2026-12-09 ship edits to /opt/data/qnz-mcp/corpora.yaml:

(1) parliament-bills record_file -> api_queue/bills.jsonl (API-fed file holds
    the same 92 bills, one complete pass 2026-10-22; the old route fails).
(2) rename corpus id parliament-hansard-index -> parliament-pb-sitemap and
    make the label explicit (order papers, committee pages — NOT Hansard
    transcripts or sittings).
(3) add expected_every (ISO 8601 duration) + stale_after (hours; 0 = exempt)
    to EVERY corpus, from the measured cadences (2026-12-07/09).
(4) parliament-bills-historical: complete=true, exempt from staleness.

Idempotent: rerunning produces the same file.
"""
import re

PATH = "/opt/data/qnz-mcp/corpora.yaml"

# name -> (expected_every, stale_after hours, comment or None)
CADENCE = {
    "beehive": ("P1D", 72, None),
    "parliament-wayback": ("P3D", 336,
        "archive publication lag — days not hours (measured 2026-12-07)"),
    "parliament-written-questions": ("P1D", 720,
        "enumerated daily; published on sitting days — House in recess since 2026-09-23, staleness during recess is source silence, not a lane fault"),
    "parliament-bills": ("P1D", 336,
        "daily enumeration; lastStageDate moves in sitting weeks"),
    "parliament-diaries": ("P7D", 720,
        "release-list drain finished (target 2,560); new releases irregular"),
    "parliament-pb-sitemap": ("P1D", 168,
        "daily sitemap crawl; lastmod moves when pages change"),
    "parliament-hansard-debates": ("P1D", 720,
        "daily PDFs on sitting days — House in recess since 2026-09-23"),
    "parliament-bills-historical": ("P7D", 0,
        "COMPLETE / exempt: drain finished (3,542 of 3,543 held; the one absent record is not published) — stale_after 0 = never flags"),
    "parliament-sops": ("P1D", 336, None),
    "parliament-sc-reports": ("P1D", 336, None),
    "parliament-papers": ("P1D", 336, None),
    "parliament-sc-evidence": ("P1D", 336, None),
    "parliament-sc-submissions": ("P1D", 336, None),
    "courts": ("P1D", 72,
        "judgments land on court days; weekend pause is normal (measured 2026-12-07)"),
    "court-mlc-data": ("P30D", 2160, None),
    "gets": ("P1D", 72, None),
    "estate-building_practitioners": ("P7D", 336,
        "weekly full pass by design (measured 2026-12-07); daily listing re-walk added 2026-12-12"),
    "estate-candidate_returns": ("P7D", 720,
        "event-driven (election returns)"),
    "estate-charities": ("P1D", 72, None),
    "estate-commerce_commission": ("P1D", 72, None),
    "estate-council_minutes": ("P1D", 72, None),
    "estate-council_procurement": ("P7D", 720,
        "watched terms pages, slow-changing"),
    "estate-councillor_interests": ("P30D", 2160,
        "annual register cycle"),
    "estate-courts": ("P1D", 72, None),
    "estate-courts-era": ("P1D", 72, None),
    "estate-courts-finder": ("P1D", 72, None),
    "estate-courts-jdo": ("P1D", 72,
        "court-day publication; weekend pause is normal (measured 2026-12-07)"),
    "estate-courts-survey": ("P30D", 2160,
        "one-off reference survey"),
    "estate-disclosures": ("P7D", 720,
        "EC publishes periodic disclosure returns"),
    "estate-elections": ("P7D", 336, None),
    "estate-fma": ("P7D", 720, "enforcement actions irregular"),
    "estate-financial_service_providers": ("P1D", 168,
        "register updates continuously"),
    "estate-grants": ("P7D", 720, "grant rounds monthly-ish"),
    "estate-iwi_directory": ("P30D", 2160, "static directory"),
    "estate-local_elections": ("P30D", 2160,
        "triennial event; listings watch only"),
    "estate-real_estate_authority": ("P7D", 720, None),
    "estate-settlement_commitments": ("P7D", 720,
        "watched pages, slow-changing"),
    "estate-tenancy_tribunal": ("P1D", 168,
        "orders land on business days; document reads held since 2026-11-24 — flags by design until the route decision"),
    "estate-news": ("P1D", 48, None),
    "estate-comments": ("P1D", 48, None),
    "estate-substack": ("P1D", 72,
        "walk daily; posts are author-driven"),
    "estate-tenders": ("P7D", 336,
        "weekly source cadence (measured 2026-12-07); host refusing reads since 2026-11-11 — flags by design until the access route is in service"),
    "estate-worksafe": ("P7D", 720, None),
    "estate-public_sector_organisations": ("P30D", 720, None),
    "estate-companies_office_statistics": ("P30D", 720,
        "monthly + yearly CSV versions"),
    "parliament-hansard-transcripts": ("P1D", 720,
        "one per sitting day — House in recess since 2026-09-23"),
    "estate-whitepages": ("P1D", 168,
        "nightly archive-capture ceilings; long-running project"),
    "estate-yellow": ("P1D", 168,
        "nightly archive-capture ceilings; long-running project"),
    "council-meetings": ("P1D", 72, None),
}

HEADER = """# expected_every / stale_after (added 2026-12-09, estate-stale-corpora@2026-12-07):
#   expected_every  ISO 8601 duration — the corpus's TRUE arrival cadence
#                   (source publication or collector pass, whichever gates
#                   arrivals; measured 2026-12-07/09, per-corpus comment where
#                   non-obvious).
#   stale_after     hours without a new arrival before the staleness watch
#                   flags the corpus (roughly 2-3x expected_every; longer where
#                   the source is known irregular). 0 = COMPLETE corpus, exempt
#                   from staleness — it will never receive new arrivals by
#                   design. A corpus CAN be legitimately stale beyond this
#                   (recess, a held host) — the watch then reports the known
#                   reason instead of treating it as a fault.
#
"""

text = open(PATH).read()
orig = text

# ---- (2) rename + label -------------------------------------------------
old_block = '''  parliament-hansard-index:
    label: "Parliament.nz pb sitemap pages (order papers, committees, info — NOT transcripts)"'''
new_block = '''  parliament-pb-sitemap:
    label: "Parliament.nz pb sitemap pages — order papers, committee pages, business info. NOT Hansard transcripts and NOT sittings data (the corpus id was 'parliament-hansard-index' until 2026-12-09; consumers mistook it for Hansard)"'''
assert old_block in text, "hansard-index block not found"
text = text.replace(old_block, new_block)

# ---- (1) bills repoint ---------------------------------------------------
old = "    record_file: /opt/data/parliament-scraper/data/bills_records.jsonl"
new = "    record_file: /opt/data/parliament-scraper/data/api_queue/bills.jsonl"
assert text.count(old) == 1
text = text.replace(old, new)

# ---- (4) bills-historical complete flag ---------------------------------
old = '''  parliament-bills-historical:
    label: "Parliament bills (historical)"
    source_category: parliamentary-record'''
new = '''  parliament-bills-historical:
    label: "Parliament bills (historical)"
    complete: true                  # drain finished (2026-12-07): 3,542 of 3,543; the one absent record is not published. Exempt from staleness (stale_after: 0).
    source_category: parliamentary-record'''
assert old in text
text = text.replace(old, new)

# ---- (3) cadence fields on every corpus ---------------------------------
lines = text.split("\n")
out = []
cur = None
added = set()
i = 0
while i < len(lines):
    line = lines[i]
    m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
    if m and not line.startswith("    "):
        cur = m.group(1)
    if cur and re.match(r"^    freshness_sla_hours:\s*\d+\s*$", line):
        out.append(line)
        if cur in CADENCE and cur not in added:
            every, stale, comment = CADENCE[cur]
            if comment:
                out.append("    # cadence: " + comment)
            out.append("    expected_every: %s" % every)
            out.append("    stale_after: %d" % stale)
            added.add(cur)
        i += 1
        continue
    out.append(line)
    i += 1

text = "\n".join(out)
# header comment above the corpora: mapping
text = text.replace("corpora:\n", HEADER + "corpora:\n", 1)

missing = set(CADENCE) - added
assert not missing, "no freshness_sla_hours anchor for: %s" % sorted(missing)
extra = added - set(CADENCE)
assert not extra, "added to unknown corpora: %s" % sorted(extra)

open(PATH, "w").write(text)
print("written; %d/%d corpora got cadence fields" % (len(added), len(CADENCE)))
