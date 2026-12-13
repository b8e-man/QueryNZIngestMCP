#!/usr/bin/env python3
"""Build the body JSON for hermes-courts-completeness@2026-12-12.

Reads the measurement at court-scraper/completeness_20261212.json and writes
the outbox body. MANGLE-SAFE: no scheme-ful addresses anywhere in the body.
"""
import json
import re

SRC = '/opt/data/court-scraper/completeness_20261212.json'
OUT = '/opt/data/qnz-mcp/replies/hermes-courts-completeness-20261212.json'

d = json.load(open(SRC))
rows = d['per_year']
ps = d['per_series']

CANON = ['NZSC', 'NZCA', 'NZHC', 'NZDC', 'NZFC', 'NZYC', 'NZEmpC', 'NZERA',
         'NZEnvC', 'NZMLC', 'NZMAC', 'NZCorC', 'NZHRRT', 'NZREADT', 'NZLCDT',
         'NZLCRO', 'NZIPT', 'NZARLA', 'NZDT', 'NZSSAA', 'NZLVT', 'NZIACDT',
         'NZPSPLA', 'NZACC']

BASELINE = {'NZHC': 15408, 'NZCA': 6928, 'NZSC': 573, 'NZDC': 4724,
            'NZFC': 788, 'NZYC': 90}

SERIES_NOTE = {
    'NZMLC': 'citations are page-based (Waiariki MB 299 style), not a per-year '
             'serial number, so the 1..N range test does not apply; the JDO '
             'page enumeration reports 413 held of 413 listed',
    'NZMAC': 'citations are page-based (Maori Appellate Court MB 603 style), not '
             'a per-year serial number, so the 1..N range test does not apply; '
             'the JDO page enumeration reports 48 held of 48 listed',
    'NZLCRO': 'the comparison index carries 779 LCRO citations; none of the four '
              'index files carries an LCRO citation in either regex shape, so 0 '
              'are held by this measure',
    'NZCorC': 'the comparison index carries 578 coronial citations; none of the '
              'four index files carries a coronial citation in either regex '
              'shape, so 0 are held by this measure',
    'NZIPT': 'the source addresses for Immigration and Protection Tribunal '
             'decisions do not carry the neutral citation, so few numbers are '
             'derivable from the index files; the series has no landed listing '
             'pages in this run',
    'NZARLA': 'held numbers derive from the queue and records carried under the '
              'ARLA series; the comparison index carries no NZARLA series',
}

LISTING_LANDED = {'NZSC', 'NZCA', 'NZHC', 'NZDC', 'NZFC', 'NZYC', 'NZEmpC',
                  'NZEnvC', 'NZMLC', 'NZMAC'}
LISTING_NOT_LANDED = ['NZERA', 'NZCorC', 'NZHRRT', 'NZREADT', 'NZLCDT',
                      'NZLCRO', 'NZIPT', 'NZARLA', 'NZDT', 'NZSSAA', 'NZLVT',
                      'NZIACDT', 'NZPSPLA', 'NZACC']


def compress(nums):
    """Consecutive runs -> [[a,b],...] (b inclusive); singletons [a,a]."""
    out = []
    for n in sorted(nums):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def fmt(n):
    return f'{n:,}'


per_series = []
table = []
for s in CANON:
    v = ps.get(s, {})
    held = v.get('held', 0)
    miss = v.get('missing_total', 0)
    lnh = v.get('listed_and_not_held', 0)
    jdo = v.get('jdo', 0)
    nl = v.get('not_listed', 0)
    years_out = []
    for r in rows:
        if r['series'] != s:
            continue
        years_out.append({
            'year': r['year'],
            'listed': r['listed_by_source'],
            'listed_basis': r['listed_basis'],
            'held': r['held'],
            'highest_held': r['highest_held'],
            'missing': r['missing_total'],
            'listed_and_not_held': r['listed_and_not_held'],
            'collectable_from_jdo': r['collectable_from_jdo'],
            'not_listed_by_source': r['not_listed_by_source'],
            'not_collectable': 0,
            'missing_numbers': {
                'listed_and_not_held': r['missing_listed'],
                'collectable_from_jdo': r['missing_jdo'],
                'not_listed_by_source_ranges': compress(r['missing_not_listed']),
            },
        })
    placed = v.get('listed_years', 0)
    if s in LISTING_LANDED and placed:
        listing = (f'landed: JDO search count, {placed} year(s) in this table; '
                   f'{fmt(v.get("listed_by_source", 0))} listed')
    elif s in LISTING_LANDED:
        listing = (f'landed: JDO search count, 2005-2026; '
                   f'{fmt(v.get("jdo_walk_listed_total", 0))} listed; '
                   'no held number anchors a year row')
    elif s == 'NZERA' and placed:
        listing = (f'landed: ERA determination pages, {placed} year(s); '
                   f'{fmt(v.get("listed_by_source", 0))} listed')
    else:
        listing = 'listing not landed - count not stated'
    entry = {
        'series': s,
        'listing': listing,
        'held': held,
        'highest_held': max((r['highest_held'] for r in years_out), default=None),
        'missing_1_to_highest_held': miss,
        'listed_and_not_held': lnh,
        'of_which_collectable_from_jdo': jdo,
        'not_listed_by_source': nl,
        'not_collectable': 0,
        'comparison_index_missing_above_highest_held':
            v.get('listed_above_highest_held', 0),
        'years': years_out,
    }
    if s in SERIES_NOTE:
        entry['note'] = SERIES_NOTE[s]
    per_series.append(entry)
    table.append([s, listing, fmt(held), fmt(miss), fmt(lnh), fmt(jdo), fmt(nl)])

# ---- counts ----
tot_held = sum(v.get('held', 0) for v in ps.values())
tot_miss = sum(v.get('missing_total', 0) for v in ps.values())
tot_lnh = sum(v.get('listed_and_not_held', 0) for v in ps.values())
tot_jdo = sum(v.get('jdo', 0) for v in ps.values())
tot_nl = sum(v.get('not_listed', 0) for v in ps.values())
baseline_now = {s: ps.get(s, {}).get('nzlii_minus_held', 0)
                for s in ('NZHC', 'NZCA', 'NZSC', 'NZDC', 'NZFC', 'NZYC')}
baseline_total = sum(baseline_now.values())
six_baseline = 15408 + 6928 + 573 + 4724 + 788 + 90
nz_in_range = sum(v.get('of_which_nzlii', 0) for v in ps.values())
nz_total = sum(v.get('nzlii_minus_held', 0) for v in ps.values())
nz_above = nz_total - nz_in_range

counts = {
    'series_measured': len(CANON),
    'series_year_rows': len(rows),
    'held_numbers': tot_held,
    'missing_numbers_1_to_highest_held': tot_miss,
    'listed_and_not_held': tot_lnh,
    'of_which_collectable_from_jdo': tot_jdo,
    'not_listed_by_source': tot_nl,
    'not_collectable': 0,
    'comparison_index_listed_missing_today': nz_total,
    'of_which_within_1_to_highest_held': nz_in_range,
    'of_which_above_highest_held': nz_above,
    'corrected_baseline_2026_12_03': 32029,
    'corrected_baseline_series': BASELINE,
    'same_method_today': nz_total,
    'same_method_today_series': baseline_now,
    'delta_vs_baseline': nz_total - 32029,
}

# ---- method ----
method = {
    'measured_at': '2026-12-12',
    'held': ('distinct neutral-citation numbers present in the courts corpus '
             'index: records.jsonl, queue.jsonl, done.jsonl and '
             'corpus_asset_ids.jsonl'),
    'our_ids': ('regex-derived from the four index files, matching both the '
                'hyphen-joined shape (2013NZHC-349) and the bracketed spaced '
                'shape ([2013] NZHC 349); the server gaps tool serves both '
                'shapes since the 6 December restart'),
    'comparison_index': ('nzlii_ids.jsonl - citations used as ids only; page '
                         'content never read'),
    'missing': ('every integer from 1 to the highest number held in that '
                'series-year that is not held'),
    'marks': {
        'listed-and-not-held': ('the number appears on a landed listing (the '
                                'comparison index, a JDO search-listing record, '
                                'or an ERA determination listing page) and is '
                                'not in the four index files'),
        'collectable from JDO': ('a qualifier on listed-and-not-held: the '
                                 'number appears on a landed JDO search-listing '
                                 'record and is therefore collectable from that '
                                 'source'),
        'not listed by the source': ('no landed listing names the number'),
        'not collectable: <reason>': ('a source statement that the number is '
                                      'withdrawn, sealed or otherwise not '
                                      'publishable; no number in the measured '
                                      'range carried such a statement, so the '
                                      'count is 0'),
    },
    'listing_counts': ('the source search count where a listing walk reports '
                       'one (JDO per-court, per-year), else the number of '
                       'distinct citations on landed listing pages, else '
                       'stated as not landed'),
    'jdo_enumeration': ('queue rows with source jdo_backwalk, jdo_api or '
                        'jdo_dc_walk, citation read from case_name, plus '
                        'citations on landed JDO search-listing records'),
    'year_guard': 'years outside 1840-2026 excluded (one malformed 2081 id)',
}

# ---- reply ----
series_lines = [
    ['series', 'listing', 'held', 'missing 1..N', 'listed-not-held',
     'of which JDO', 'not listed']
] + table

reply = {
    'what': ('the per-series, per-year completeness table for the courts '
             'corpus; first table of the monthly series'),
    'measured': '2026-12-12',
    'headline': {
        'series_measured': len(CANON),
        'series_year_rows': len(rows),
        'numbers_held': fmt(tot_held),
        'missing_numbers_1_to_highest_held': fmt(tot_miss),
        'listed_and_not_held': fmt(tot_lnh),
        'of_which_collectable_from_jdo': fmt(tot_jdo),
        'not_listed_by_source': fmt(tot_nl),
        'not_collectable': '0',
    },
    'baseline_reconciliation': {
        'corrected_baseline_2026_12_03': fmt(32029),
        'same_method_today': fmt(nz_total),
        'delta': f'+{nz_total - 32029}',
        'series_today': {k: fmt(v) for k, v in baseline_now.items()},
        'six_named_series_note': (
            'the 3 December correction named six series whose numbers summed '
            f'to {fmt(six_baseline)}; the remaining {fmt(32029 - six_baseline)} '
            'of the 32,029 were the other comparison-index series, today '
            f'{fmt(nz_total - baseline_total)}'),
        'delta_detail': ('NZHC +2 and NZDC +8 against the 3 December numbers; '
                         'the method is identical and the ten numbers are '
                         'index churn between the two measurement dates'),
        'why_the_table_total_differs': (
            'the comparison-index figure counts every listed number absent '
            'from the four files, including numbers above the highest held in '
            f'their year ({fmt(nz_above)} such numbers). The table is bounded '
            'at the highest held per year, so its comparison-index part is '
            f'{fmt(nz_in_range)}; {fmt(nz_in_range)} + {fmt(nz_above)} = '
            f'{fmt(nz_total)}. The table also marks as listed-and-not-held '
            f'{fmt(tot_lnh - nz_in_range)} numbers that are listed only on a '
            'non-comparison listing (ERA determination pages, JDO '
            'search-listing records), which the comparison-index figure does '
            'not count.'),
    },
    'series_table': series_lines,
    'how_to_read': [
        'each year row holds: the listing count, the numbers held, the highest '
        'number held, every number from 1 to that highest number that is not '
        'held, and each missing number marked exactly one of listed-and-not-held '
        '(with collectable-from-JDO where that applies), not listed by the '
        'source, or not collectable with its reason',
        'where a series has no landed listing pages the listing column reads '
        '"listing not landed - count not stated"; no count is guessed',
        'numbers are measurements with their method; they are not conclusions '
        'about any court\'s publishing practice',
    ],
}

# ---- caveats ----
caveats = [
    ('NZERA: the Authority numbers determinations per registry (Auckland, '
     'Christchurch, Wellington) within each year; the held and missing columns '
     'count each numeral once regardless of registry, so the NZERA range test '
     'is conservative - a numeral held in one registry is not counted missing '
     'for another.'),
    ('NZERA: the ERA determination listing pages are landed for 2000-2026; the '
     'four index files carry ERA citations only from 2019, so the table shows '
     'the years where a held number anchors the 1..N range (2019-2026).'),
    ('"not listed by the source" means no landed listing names the number. For '
     'a series with landed listing pages that is a strong statement for the '
     'years shown; for a series whose listing is not landed it is only a '
     'statement about the sources landed so far, not that the number was never '
     'published.'),
    ('Tribunal series with no landed listing pages: ' +
     ', '.join(LISTING_NOT_LANDED) + '. Their held numbers are stated; their '
     'listing counts are not.'),
    ('NZMLC and NZMAC: page-based citations (MB), so the serial range test is '
     'not applicable; the JDO page enumeration is stated in the series note.'),
    ('NZLCRO and NZCorC: the comparison index carries citations for these '
     'series, but the four index files carry none in either regex shape; their '
     'listed numbers are counted above the highest held (no held anchor).'),
    ('NZIPT: source addresses do not embed the neutral citation, so the held '
     'count is low against documents held; the listing is not landed.'),
    ('JDO listing counts are the source search counts from the 10 December '
     '2026 walk; a count is as at that date, not today. A 2026 count is a '
     'part-year count.'),
    ('The table shows a year only where at least one number is held in that '
     'series-year; listed numbers in years with no held number are counted in '
     'the comparison-index reconciliation, not in a year row.'),
    ('held follows the corpus index as defined for this table (records, queue, '
     'done and asset ids together): a number carried in the queue is counted '
     'held even where its document has not yet landed.'),
    ('not collectable: 0 - no number in any measured range carried a source '
     'statement of withdrawal, sealing or non-publication.'),
    ('the comparison index is used as ids only; its page content is never read, '
     'so no count here depends on it beyond the number list it carries.'),
]

body = {
    'request_id': 'hermes-courts-completeness@2026-12-12',
    'kind': 'report',
    'section': 'report',
    'amends': 'estate-courts-standing@2026-12-03',
    'reply': reply,
    'method': method,
    'per_series': per_series,
    'counts': counts,
    'caveats': caveats,
}

raw = json.dumps(body, ensure_ascii=False, indent=1)
assert not re.search(r'https?://', raw), 'scheme-ful address in body'
with open(OUT, 'w') as f:
    f.write(raw)
print('wrote', OUT, len(raw), 'bytes')
print('counts:', json.dumps(counts))
