#!/bin/bash
# Status rows for the six Panoptic replies posted 2026-12-17T22:4xZ.
set -u
cd /opt/data/qnz-mcp
st () { python3 channel_post.py status "$@" || exit 1; }

st --request "estate-panoptic-15a5442bdaa0@2026-12-17" --section past-roles --state blocked \
   --corpus estate-companies_office_statistics
st --request "estate-panoptic-956bb112ce2f@2026-12-17" --section waiting-on-a-reader --state accepted \
   --corpus estate-courts-finder
st --request "estate-panoptic-8bb16ece3fbd@2026-12-18" --section insolvency-register --state blocked \
   --last-block "portal.api.business.govt.nz|2026-12-01T15:12:00Z|a challenge page (captcha); a challenged read is a failed read; not solved, not routed around"
st --request "estate-panoptic-8929755cc992@2026-12-18" --section dunedin --state done \
   --corpus estate-councillor_interests --next-run 2027-01-17T00:00:00Z
st --request "estate-panoptic-8929755cc992@2026-12-18" --section kaipara --state done \
   --corpus estate-councillor_interests --next-run 2027-01-17T00:00:00Z
st --request "estate-panoptic-8929755cc992@2026-12-18" --section gisborne --state blocked \
   --corpus estate-councillor_interests
st --request "estate-panoptic-7ab9aa0a222b@2026-12-18" --section courts-coverage --state collecting \
   --corpus estate-courts-finder --next-run 2027-01-12T21:00:00Z
st --request "estate-panoptic-7ab9aa0a222b@2026-12-18" --section courts-coverage-jdo --state collecting \
   --corpus estate-courts-jdo
st --request "estate-panoptic-aa9224772506@2026-12-18" --section unread-classes --state accepted \
   --corpus estate-courts-era
echo "STATUS ROWS POSTED"
