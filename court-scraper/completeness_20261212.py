#!/usr/bin/env python3
"""Per-series/per-year courts completeness measurement, 2026-12-12.

Method (as ordered in hermes-courts-completeness@2026-12-12):
  - comparison index: /opt/data/court-scraper/nzlii_ids.jsonl (ids only)
  - our ids: server regexes (GAP_CITE_RE hyphen shape + GAP_CITE_LOOSE
    bracketed-spaced shape) over the four index files
  - source listing counts: distinct citations seen on landed listing pages
    (estate courts/courts-jdo/courts-era/courts-finder manifests + case_page
    records), per series-year
  - JDO enumeration: queue rows with source jdo_backwalk/jdo_api, citation
    read from case_name
"""
import json, re, os, collections, urllib.parse as up

BASE = '/opt/data'
INDEX = [f'{BASE}/court-scraper/records.jsonl',
         f'{BASE}/court-scraper/queue.jsonl',
         f'{BASE}/court-scraper/done.jsonl',
         f'{BASE}/court-scraper/corpus_asset_ids.jsonl']
NZLII = f'{BASE}/court-scraper/nzlii_ids.jsonl'

CANON = ['NZSC', 'NZCA', 'NZHC', 'NZDC', 'NZFC', 'NZYC', 'NZEmpC', 'NZERA',
         'NZEnvC', 'NZMLC', 'NZMAC', 'NZCorC', 'NZHRRT', 'NZREADT', 'NZLCDT',
         'NZLCRO', 'NZIPT', 'NZARLA', 'NZDT', 'NZSSAA', 'NZLVT', 'NZIACDT',
         'NZPSPLA', 'NZACC']
VARIANTS = {'NZSAAA': 'NZSSAA', 'NZREAT': 'NZREADT', 'NZACDT': 'NZIACDT',
            'NZRLA': 'NZARLA', 'NZRAL': 'NZARLA'}
BY_UPPER = {s.upper(): s for s in CANON}

def canon(series):
    s = series.strip()
    u = s.upper().replace(' ', '')
    if u in VARIANTS:
        return VARIANTS[u]
    return BY_UPPER.get(u, s.upper())

GAP_CITE_RE = re.compile(r"(19|20)(\d{2})[-_]?(NZ[A-Za-z]{2,8})[-_](\d{1,4})(?!\d)")
GAP_CITE_LOOSE = re.compile(r"\[(19|20)(\d{2})\]\s+(NZ[A-Za-z]{2,8})\s+(\d{1,4})(?!\d)")


def cites(text):
    out = []
    if not text:
        return out
    for m in GAP_CITE_RE.finditer(text):
        out.append((canon(m.group(3)), int(m.group(1) + m.group(2)), int(m.group(4))))
    for m in GAP_CITE_LOOSE.finditer(text):
        out.append((canon(m.group(3)), int(m.group(1) + m.group(2)), int(m.group(4))))
    return out


def key(s, y, n):
    return (s, int(y), int(n))


# ---- held ids from the four index files (server method) ----
held = collections.defaultdict(set)      # (series,year) -> nums
held_src = collections.Counter()
for path in INDEX:
    for line in open(path, errors='replace'):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        for field in ('url', 'path', 'case_name', 'case_slug', 'citation'):
            s = up.unquote(str(row.get(field) or ''))
            for c in cites(s):
                held[(c[0], c[1])].add(c[2])

# ---- JDO enumeration (queue rows, source jdo_*) ----
jdo = collections.defaultdict(set)
jdo_rows = 0
for line in open(f'{BASE}/court-scraper/queue.jsonl', errors='replace'):
    try:
        r = json.loads(line)
    except ValueError:
        continue
    if r.get('source') not in ('jdo_backwalk', 'jdo_api', 'jdo_dc_walk'):
        continue
    jdo_rows += 1
    for c in cites(r.get('case_name') or ''):
        jdo[(c[0], c[1])].add(c[2])

# ---- JDO search-listing pages (case names on landed listing records) ----
jdo_listed = collections.defaultdict(set)
for line in open(f'{BASE}/querynz-estate/sources/courts-jdo/manifest.jsonl',
                 errors='replace'):
    try:
        r = json.loads(line)
    except ValueError:
        continue
    if r.get('content_type') != 'application/json':
        continue
    f = r.get('file') or ''
    if not f.startswith('/'):
        f = os.path.join(f'{BASE}/querynz-estate/sources/courts-jdo', f)
    try:
        body = open(f, encoding='utf-8', errors='replace').read()
    except OSError:
        continue
    for c in cites(body):
        jdo_listed[(c[0], c[1])].add(c[2])

# ---- JDO walk's own per-court per-year listing counts (source count field) ----
JDO_COURT = {'SUPREME COURT': 'NZSC', 'COURT OF APPEAL': 'NZCA',
             'HIGH COURT': 'NZHC', 'DISTRICT COURT': 'NZDC',
             'FAMILY COURT': 'NZFC', 'YOUTH COURT': 'NZYC',
             'EMPLOYMENT COURT': 'NZEmpC', 'ENVIRONMENT COURT ': 'NZEnvC',
             'MĀORI LAND COURT ': 'NZMLC', 'MĀORI APPELLATE COURT': 'NZMAC'}
jdo_walk_listed = {}          # (series, year) -> listed count
jdo_walk_held = {}
try:
    _w = json.load(open(f'{BASE}/court-scraper/jdo_dc_walk_results.json'))
    for court, years in _w.get('stats', {}).items():
        s = JDO_COURT.get(court)
        if not s:
            continue
        for y, v in years.items():
            if 'listed' in v and v['listed'] is not None:
                jdo_walk_listed[(s, int(y))] = int(v['listed'])
            if v.get('held'):
                jdo_walk_held[(s, int(y))] = int(v['held'])
except (OSError, ValueError):
    pass

# ---- comparison index ----
nzlii = collections.defaultdict(set)
for line in open(NZLII):
    r = json.loads(line)
    nzlii[(canon(r['series']), int(r['year']))].add(int(r['num']))

# ---- listing counts from landed listing records ----
listed = collections.defaultdict(set)
listing_src = collections.defaultdict(set)   # (series,year) -> set of source names
listing_years = collections.Counter()

def add_listing_from_text(text, source):
    for s, y, n in cites(text):
        listed[(s, y)].add(n)
        listing_src[(s, y)].add(source)
        listing_years[source] += 1

# estate manifests: listing pages + case pages
for d in ('courts', 'courts-jdo', 'courts-era', 'courts-finder', 'courts-survey'):
    mp = f'{BASE}/querynz-estate/sources/{d}/manifest.jsonl'
    if not os.path.exists(mp):
        continue
    for line in open(mp, errors='replace'):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        kind = r.get('kind')
        if kind not in ('listing_page', 'listing_walk', 'feed', 'case_page',
                        'web-page', 'other'):
            continue
        f = r.get('file') or ''
        if not f.startswith('/'):
            f = os.path.join(os.path.dirname(mp), f)
        # JDO search-api JSON listing pages carry caseName citations
        if d == 'courts-jdo' and kind == 'other':
            try:
                body = open(f, encoding='utf-8', errors='replace').read()
            except OSError:
                continue
            for s, y, n in cites(body):
                listed[(s, y)].add(n)
                listing_src[(s, y)].add('JDO listing')
        elif kind in ('listing_page', 'web-page', 'feed', 'case_page'):
            try:
                body = open(f, encoding='utf-8', errors='replace').read()
            except OSError:
                continue
            src = {'courts': 'courtsofnz listing', 'courts-finder': 'MOJ tribunal listing',
                   'courts-era': 'ERA listing', 'courts-survey': 'court survey'}.get(d, d)
            add_listing_from_text(body, src)
        elif kind == 'other' and d == 'courts':
            # the courts-listing jsonl (old estate listing body)
            try:
                body = open(f, encoding='utf-8', errors='replace').read()
            except OSError:
                continue
            add_listing_from_text(body, 'courtsofnz listing')

# ERA listing hrefs: year_NZERA_Court_N.pdf
era_dir = f'{BASE}/querynz-estate/sources/courts-era'
if os.path.isdir(era_dir):
    for line in open(f'{era_dir}/manifest.jsonl', errors='replace'):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get('kind') != 'web-page':
            continue
        f = r.get('file') or ''
        if not f.startswith('/'):
            f = os.path.join(era_dir, f)
        try:
            body = open(f, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        for m in re.finditer(r'((?:19|20)\d{2})_NZERA_[A-Za-z]+_(\d+)\.pdf', body):
            listed[('NZERA', int(m.group(1)))].add(int(m.group(2)))
            listing_src[('NZERA', int(m.group(1)))].add('ERA listing')

# records.jsonl case_page rows are listing-ish without citations mostly; include
for line in open(f'{BASE}/court-scraper/records.jsonl', errors='replace'):
    try:
        r = json.loads(line)
    except ValueError:
        continue
    if r.get('kind') in ('case_page', 'media_release'):
        add_listing_from_text(json.dumps(r), 'courtsofnz case page')

# ---- per series/year measurement ----
rows = []
series_tot = collections.defaultdict(collections.Counter)
for s in CANON:
    years = sorted(y for y in {y for (ss, y) in held if ss == s}
                   if 1840 <= y <= 2026)
    for y in years:
        h = held[(s, y)]
        mx = max(h)
        miss = [n for n in range(1, mx + 1) if n not in h]
        lst = nzlii.get((s, y), set())
        jd = jdo.get((s, y), set()) | jdo_listed.get((s, y), set())
        lst_set = listed.get((s, y), set())
        if (s, y) in jdo_walk_listed:
            listed_n = jdo_walk_listed[(s, y)]
            listed_basis = 'JDO search count'
        elif lst_set:
            listed_n = len(lst_set)
            listed_basis = 'distinct citations on landed listing pages'
        else:
            listed_n = None
            listed_basis = 'listing not landed'
        inc = [n for n in miss if n in lst or n in jd or n in lst_set]
        inc_nz = [n for n in miss if n in lst]
        jdon = [n for n in miss if n in jd]
        notl = [n for n in miss if n not in lst and n not in jd and n not in lst_set]
        rows.append({
            'series': s, 'year': y,
            'listed_by_source': listed_n,
            'listed_basis': listed_basis,
            'listed_sources': sorted(listing_src.get((s, y), [])),
            'held': len(h), 'highest_held': mx,
            'missing_total': len(miss),
            'listed_and_not_held': len(inc),
            'of_which_nzlii': len(inc_nz),
            'collectable_from_jdo': len(jdon),
            'not_listed_by_source': len(notl),
            'not_collectable': 0,
            'missing_listed': inc, 'missing_jdo': jdon,
            'missing_not_listed': notl,
        })
        st = series_tot[s]
        st['held'] += len(h); st['missing_total'] += len(miss)
        st['listed_and_not_held'] += len(inc); st['not_listed'] += len(notl)
        st['of_which_nzlii'] += len(inc_nz)
        st['jdo'] += len(jdon)
        if listed_n is not None:
            st['listed_by_source'] += listed_n
            st['listed_years'] += 1
        st['years'] += 1

# series-level cross-check: nzlii minus ours over all years (baseline definition)
for s in CANON:
    series_tot[s]['jdo_walk_listed_total'] = sum(
        v for (ss, y), v in jdo_walk_listed.items() if ss == s)
    a = {(y, n) for (ss, y), ns in nzlii.items() if ss == s and 1840 <= y <= 2026
         for n in ns}
    b = {(y, n) for (ss, y), ns in held.items() if ss == s and 1840 <= y <= 2026
         for n in ns}
    series_tot[s]['nzlii_ids'] = len(a)
    series_tot[s]['nzlii_minus_held'] = len(a - b)
    above = 0
    for (y, n) in (a - b):
        if (s, y) in held and n <= max(held[(s, y)]):
            continue
        above += 1
    series_tot[s]['listed_above_highest_held'] = above

out = {
    'generated': '2026-12-12',
    'jdo_queue_rows': jdo_rows,
    'per_series': {s: dict(series_tot[s]) for s in CANON},
    'per_year': rows,
    'listing_sources': sorted({src for v in listing_src.values() for src in v}),
}
with open(f'{BASE}/court-scraper/completeness_20261212.json', 'w') as f:
    json.dump(out, f, indent=1)
print('rows', len(rows))
for s in CANON:
    c = series_tot[s]
    print(f"{s:8s} held={c['held']:6d} miss={c['missing_total']:6d} "
          f"listed-nh={c['listed_and_not_held']:6d} jdo={c['jdo']:5d} "
          f"notlist={c['not_listed']:7d} nzlii-ours={c['nzlii_minus_held']:6d} "
          f"above={c['listed_above_highest_held']:6d} lyears={c['listed_years']}")
print('TOTALS missing', sum(c['missing_total'] for c in series_tot.values()),
      '| listed_not_held', sum(c['listed_and_not_held'] for c in series_tot.values()),
      '| not_listed', sum(c['not_listed'] for c in series_tot.values()),
      '| nzlii-ours', sum(c['nzlii_minus_held'] for c in series_tot.values()))
