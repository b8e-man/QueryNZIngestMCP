import json

BODY = '/opt/data/qnz-mcp/replies/body_tenancy_rea_final_20261218.json'
BOARD = '/opt/data/querynz-estate/asks-board.md'
OUT_ID = 'out-80b2c8a6d37d1f4e'

b = json.load(open(BODY))
t = b['tenancy_tribunal']
bm = t['by_month']
rows = ', '.join('%s %d/%d (%d to gather)' % (m, v['documents_held'], v['orders_enumerated'], v['still_to_gather'])
                 for m, v in bm.items())
rea = b['real_estate_authority']['by_year']
rea_line = ', '.join('%s %d/%d (0 outstanding)' % (y, v['cases_with_a_whole_document'], v['our_cases_enumerated'])
                     for y, v in rea.items())
lt = t['landed_2026_12_18']

block = []
block.append('')
block.append('## 2026-12-18 (UTC 12:05Z) — WORK ANSWERED: estate-tenancy-rea-short@2026-12-18 completion count posted (in-5a103712204e8c28)')
block.append('- %s (`in-5a103712204e8c28`, ask received 2026-12-17T21:15:08Z): the completion count owed from the 10:39Z progress reply is now posted as `%s`, request `%s`, amends `estate-tenancy-rea-short@2026-12-18`, answers `in-5a103712204e8c28`, body_size %d B, outbox line 171 at 12:05:30Z, verified by grep. Status rows `estate-tenancy_tribunal` and `estate-real_estate_authority` both set `done` at 2026-12-18T12:05:33Z.'
             % (b['request_id'], OUT_ID, b['request_id'], 18232))
block.append('- Tenancy lane drained: %d orders enumerated, %d documents held, %d still to gather. By month — %s. The 12 uncaptured are the failed reads listed below, one ledger row each; every other order in these months has its whole document with the hash of the bytes as fetched.'
             % (t['totals']['orders_enumerated'], t['totals']['documents_held'], t['totals']['still_to_gather'], rows))
block.append('- Reads finished 2026-12-18T12:01:20Z, inside the 14:00Z commitment: last pass landed 565 documents 11:14:04Z-12:01:20Z at ~717 docs/h; %d documents landed across today\'s passes (by month: %s).' % (lt['total'], ', '.join('%s %d' % (m, n) for m, n in lt['by_month'].items())))
block.append('- Failed reads, 12, each with host, address, time and reason: %s. All forms.justice.govt.nz, all "source reset the connection across three attempts; a different order document on the same host returned whole the same hour". Recorded 09:37:39Z (238517176, 240900128, 261184203), 10:37:12Z (261282544, 262498781, 262618465), 11:13:22Z (262962608, 263133635, 263447391), 11:19-11:33Z (264047449, 265033748, 265608433). Not re-asked in place; full rows in the reply body.'
             % (', '.join(r['order_id'] + ' (' + r['published_date'] + ')' for r in t['uncaptured'])))
block.append('- Real Estate Authority section unchanged from the 2026-12-17 reply: %s — every case the listing shows for those years is held with at least one whole document, so nothing is outstanding and no reads are planned for these years.' % rea_line)
block.append('- Diagnostics behind the date that hold as recorded: the 09:42Z pass landed 595 then stopped on 3 resets; the 10:37Z pass landed 395 then stopped on 3 resets; the 11:13Z pass landed 565 and finished "done". The three wedge trios were retired by order id (set_aside 24 fetch rows: 12 order_id-keyed = the retired addresses, 12 legacy url-keyed = exclude nothing). The durable `get(url, item=None)` re-key landed at 11:12Z, before the 11:13:46Z pass start, so a fresh poison trio retires without a manual clear.')
block.append('- Nothing else posted to the channel: no other outbox message, no other status row. No ruling needed. The progress reply `out-a41c0ae02e37b53e` (10:39:19Z) remains in the thread ahead of this completion reply.')
block.append('- Watermark remains in-6877bb11623504e4 (inbox tail, 256 lines, 0 rows after it; no new inbound ask this tick).')

text = '\n'.join(block) + '\n'

existing = open(BOARD).read()
assert OUT_ID not in existing, 'completion reply already mirrored'
assert b['request_id'] not in existing, 'request id already on board'
for bad in ('???', 'wait:', 'TBD', 'actually', 'Verifying'):
    assert bad not in text, bad

with open(BOARD, 'a') as f:
    f.write(text)

after = open(BOARD).read()
assert OUT_ID in after and b['request_id'] in after
assert after.endswith('Watermark remains in-6877bb11623504e4 (inbox tail, 256 lines, 0 rows after it; no new inbound ask this tick).\n')
print('MIRROR OK; board lines now', after.count('\n') + 1, 'block bytes', len(text))
print(text)
