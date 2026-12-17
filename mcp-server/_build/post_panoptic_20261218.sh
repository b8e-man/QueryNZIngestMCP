#!/bin/bash
# Post the six Panoptic replies for the 2026-12-18 filings, one per request id,
# each answering its own in-id. Stops on the first failure.
set -u
cd /opt/data/qnz-mcp
OUT=build_out
D=./_build/out

post () {  # rid, body-file, in-id
  echo "--- $1"
  python3 channel_post.py message --kind reply --request "$1" --body "$2" --answers-message-id "$3" || exit 1
}

post "estate-panoptic-15a5442bdaa0@2026-12-17" "$D/pan_estate_panoptic_15a5442bdaa0_2026_12_17.json" "in-fdf796fe88aacb29" || exit 1
post "estate-panoptic-956bb112ce2f@2026-12-17" "$D/pan_estate_panoptic_956bb112ce2f_2026_12_17.json" "in-6c18d6f446a8cd84" || exit 1
post "estate-panoptic-8bb16ece3fbd@2026-12-18" "$D/pan_estate_panoptic_8bb16ece3fbd_2026_12_18.json" "in-7e3e26b0417bb9b2" || exit 1
post "estate-panoptic-8929755cc992@2026-12-18" "$D/pan_estate_panoptic_8929755cc992_2026_12_18.json" "in-d5e3834b2b70f7aa" || exit 1
post "estate-panoptic-7ab9aa0a222b@2026-12-18" "$D/pan_estate_panoptic_7ab9aa0a222b_2026_12_18.json" "in-8aedb66c5b36635e" || exit 1
post "estate-panoptic-aa9224772506@2026-12-18" "$D/pan_estate_panoptic_aa9224772506_2026_12_18.json" "in-dcdeb38da772ecc6" || exit 1
echo "ALL SIX POSTED"
