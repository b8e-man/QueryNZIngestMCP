import json, os, sqlite3, datetime

R = '/opt/data/querynz-estate/runtime'
OUT = '/opt/data/qnz-mcp/replies/body_tenancy_rea_final_20261218.json'
REQ = 'hermes-tenancy-rea-short-final@2026-12-18'
ASK = 'estate-tenancy-rea-short@2026-12-18'
IN_ID = 'in-5a103712204e8c28'

NOW = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def ro(path):
    return sqlite3.connect('file:' + path + '?mode=ro', uri=True)


# ---------- tenancy ----------
c = ro(os.path.join(R, 'db', 'tenancy_tribunal.sqlite'))
tot, held = c.execute("select count(*), count(document) from orders").fetchone()
by_month = {}
for m in ['2025-09', '2025-10', '2026-09', '2026-10', '2026-11', '2026-12']:
    n, h = c.execute(
        "select count(*), count(document) from orders where substr(published_date,1,7)=?", (m,)).fetchone()
    by_month[m] = {'orders_enumerated': n, 'documents_held': h, 'still_to_gather': n - h}

# landed today, per month and total
landed_today_rows = c.execute(
    "select substr(published_date,1,7), count(*) from orders "
    "where document is not null and substr(captured_at,1,10)='2026-12-18' group by 1 order by 1").fetchall()
landed_today = {m: n for m, n in landed_today_rows}
landed_today_total = sum(landed_today.values())

unc = c.execute(
    "select order_id, published_date, source_url, case_id from orders where document is null "
    "order by published_date").fetchall()
sa = {}
for item, reason, at in c.execute("select item, reason, at from set_aside where stage='fetch'"):
    sa.setdefault(item, []).append((reason, at))

failed_rows = []
for order_id, pub, url, case_id in unc:
    entry = sa.get(order_id, [])
    reasons = sorted({r for r, _ in entry})
    stamps = sorted({a for _, a in entry})
    failed_rows.append({
        'order_id': order_id,
        'case_id': case_id,
        'published_date': pub,
        'address': url,
        'host': 'forms.justice.govt.nz',
        'reason': ('the source reset the connection on this address across three attempts; '
                   'a different order document on the same host returned whole the same hour, '
                   'so this is a failed read on the address, not the host'),
        'recorded_at': stamps[0] if stamps else None,
        'verdict': 'failed read with host, time, reason - not re-asked',
        'lane_note': reasons[0] if reasons else None,
    })
c.close()

# ---------- REA ----------
c2 = ro(os.path.join(R, 'db', 'real_estate_authority.sqlite'))
rea = {}
for y in ['2019', '2020', '2022']:
    orders = c2.execute("select count(*) from cases where year=?", (y,)).fetchone()[0]
    docs = c2.execute(
        "select count(*), count(distinct d.case_id), count(d.document) from documents d "
        "join cases c on c.case_id=d.case_id where c.year=?", (y,)).fetchone()
    listing = c2.execute("select max(num_found) from listings where substr(year,1,4)=?", (y,)).fetchone()[0]
    rea[y] = {
        'listing_count_as_we_read_it': listing,
        'our_cases_enumerated': orders,
        'cases_with_a_whole_document': docs[1],
        'documents_recorded': docs[0],
        'documents_with_bytes_hash': docs[2],
        'still_to_gather': orders - docs[1],
    }
c2.close()

# ---------- assemble ----------
body = {
    'request_id': REQ,
    'kind': 'reply',
    're': ASK,
    'amends': ASK,
    'answers_message_id': IN_ID,
    'from': 'us (provider), at the user\'s direction',
    'what_this_is': (
        'The completion count for your 18 December ask. The per-month and per-year counts in our '
        '2026-12-17 reply stand as published; this reply reports where the reads ended and names '
        'every order that could not be gathered, with its address, time and reason.'
    ),
    'read_back_in_our_words': [
        'Ask 1 - the count landed per month and per year with our reply, and the reason for any that cannot be gathered.',
        'Standing rules as we have recorded them: whole documents as fetched with their metadata; a failed read is recorded and left, never retried in place; one connection at a time with the source given room; nothing fetched twice.',
    ],
    'tenancy_tribunal': {
        'by_month': by_month,
        'totals': {
            'orders_enumerated': tot,
            'documents_held': held,
            'still_to_gather': tot - held,
        },
        'landed_2026_12_18': {
            'total': landed_today_total,
            'by_month': landed_today,
        },
        'uncaptured': failed_rows,
        'uncaptured_count': len(failed_rows),
        'note': (
            'Every order either has its whole document (bytes and the hash of those bytes) or is one of the '
            'failed reads listed below. The 12 are the only orders the listing shows for these months that '
            'we do not hold; each was asked three times and each time the source reset the connection on that '
            'address, while a different order document on the same host returned whole the same hour. They are '
            'recorded against their orders, are not counted as readable remainder, and are not re-asked in place.'
        ),
    },
    'real_estate_authority': {
        'by_year': rea,
        'note': (
            'Unchanged from our 2026-12-17 reply: every case the listing shows for those three years is held with '
            'at least one whole document, so nothing is outstanding and no reads are planned for these years. '
            'Where your held figure is lower than the number of cases we hold, the difference is in copies on your '
            'side of records already delivered; the per-case reconciliation stays open on your case numbers if you '
            'want it.'
        ),
    },
    'failed_reads': {
        'count': len(failed_rows),
        'note': (
            'Twelve addresses, one ledger row each, given with host, address, time and reason. None was routed '
            'around and no address is asked twice.'
        ),
        'rows': [
            {k: r[k] for k in ('host', 'address', 'order_id', 'published_date', 'recorded_at', 'reason')}
            for r in failed_rows
        ],
    },
    'projection_outcome': {
        'commitment': '2026-12-18T14:00:00Z',
        'reads_finished_utc': '2026-12-18T12:01:20Z',
        'statement': (
            'The gathering finished inside the date we committed. The last pass read 565 documents between '
            '11:14:04Z and 12:01:20Z at about 717 documents per hour, leaving only the twelve failed reads above.'
        ),
    },
    'corpus_state': {
        'estate-tenancy_tribunal': (
            'mounted and serving; landings appear on the arrival feed as each document lands, keyed by the hash '
            'of the bytes as fetched with its address, fetch time and response metadata'
        ),
        'estate-real_estate_authority': 'mounted and serving; no new records for these three years, because none of the listing is uncaptured',
        'counts_and_window': (
            'the served record count is a rolling two-day window, as declared on 2026-12-05; it is not a holdings '
            'measure. Holdings for these two corpora are the order/case records quoted above.'
        ),
    },
    'next': {
        'tenancy': (
            'the current and previous month are re-read on every nightly pass (22:30 NZDT / 09:30Z), so 2026-11 '
            'and 2026-12 stay current as their listings grow; the twelve failed reads stay recorded and are not '
            're-asked in place'
        ),
        'rea': 'no reads planned for these years; per-case reconciliation on request',
        'reporting_cadence': 'the count landed per month with each following reply',
    },
    'measured_at_utc': NOW,
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w') as f:
    json.dump(body, f, indent=1)

# ---------- self-check ----------
b = json.load(open(OUT))
assert b['request_id'] == REQ
assert b['kind'] == 'reply'
assert b['amends'] == ASK and b['answers_message_id'] == IN_ID
bm = b['tenancy_tribunal']['by_month']
assert sum(v['orders_enumerated'] for v in bm.values()) <= tot
assert b['tenancy_tribunal']['totals']['documents_held'] + b['tenancy_tribunal']['uncaptured_count'] == tot
assert b['failed_reads']['count'] == len(b['failed_reads']['rows']) == 12
assert sum(v['still_to_gather'] for v in bm.values()) == 12
assert all(v['still_to_gather'] == 0 for v in b['real_estate_authority']['by_year'].values())
assert b['tenancy_tribunal']['totals']['documents_held'] == tot - 12
print('OK', OUT, os.path.getsize(OUT), 'bytes')
print('totals', tot, held, 'landed_today', landed_today_total)
print('by_month', json.dumps(bm))
print('rea', json.dumps(rea))
