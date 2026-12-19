#!/usr/bin/env python3
"""Build the Panoptic product-goals note for the consumer (2026-12-18).

A NOTE, not a request: no answer is owed. Outcome of an ideation session plus
the build direction. House rules: no scheme-ful URL literals; body round-trips
through json and is re-read from disk before any post.
"""
import json
import os

OUT = "/opt/data/qnz-mcp/replies/body_panoptic_goals_20261218.json"

body = {
    "request_id": "hermes-panoptic-goals@2026-12-18",
    "kind": "report",
    "from": "us (provider), at the user's direction",
    "what_this_is": "A note, not a request. The outcome of an internal ideation session "
                    "on what the product is for and who it serves, and the direction we "
                    "are about to start building in. No answer is owed.",
    "note": {
        "outcome_of": "an ideation session",
        "building_direction": "we are going to start building in this direction",
        "alignment": "much of our work to date is both aligned and unaligned with this "
                     "direction, and we name that plainly rather than present the whole "
                     "estate as if it already fit",
        "panoptic": "the Panoptic interface is a window into the whole corpora",
    },
    "product_goals": {
        "frame": "Each goal is an outcome the Panoptic interface must make visible.",
        "bands": [
            {"band": "Coverage - prove completeness",
             "goals": [
                 {"id": "G1", "goal": "Total inventory",
                  "demonstrates": "every corpus, count, date range, freshness and whether "
                                  "it holds bytes, in one view"},
                 {"id": "G2", "goal": "Completeness against the source",
                  "demonstrates": "what is held against the source's own stated count, "
                                  "the difference named where they differ"},
                 {"id": "G3", "goal": "Verified absence",
                  "demonstrates": "no record exists for X as evidenced absence, with the "
                                  "methodology attached"},
                 {"id": "G4", "goal": "Holds are visible",
                  "demonstrates": "anything not held or not landed appears as a declared "
                                  "hold with its reason; nothing is silently absent"},
             ]},
            {"band": "Liveness - prove it is current",
             "goals": [
                 {"id": "G5", "goal": "Arrivals and the change feed",
                  "demonstrates": "new, changed, removed and restored, live; a removal "
                                  "shows as an event, never as silence"},
                 {"id": "G6", "goal": "Acquisition state per lane",
                  "demonstrates": "queue, done, target and rate per lane, the gathering "
                                  "shown from outside"},
             ]},
            {"band": "Provenance - prove it is defensible",
             "goals": [
                 {"id": "G7", "goal": "Per-record provenance",
                  "demonstrates": "every record's capture block (as-received hash, fetch "
                                  "time, HTTP status) with model-made fields named "
                                  "separately, never blended"},
                 {"id": "G8", "goal": "Independent origins",
                  "demonstrates": "for any claim, how many independent origins carry it, "
                                  "with syndicated copy collapsed to one"},
             ]},
            {"band": "Identity and relationships - the product itself",
             "goals": [
                 {"id": "G9", "goal": "Entity resolution",
                  "demonstrates": "one entity across every corpus and across time, name "
                                  "variants and stable ids"},
                 {"id": "G10", "goal": "Relationship graph",
                  "demonstrates": "temporal edges (director to entity to entity) with "
                                  "validity dates and cross-directorships surfaced"},
             ]},
            {"band": "Contract and decision - land the value",
             "goals": [
                 {"id": "G11", "goal": "Consumer contract surface",
                  "demonstrates": "asks answered, zero unanswered ids, stable request ids, "
                                  "declared vocabulary, round-trip verified"},
                 {"id": "G12", "goal": "Rights and licensing",
                  "demonstrates": "what may be used and what may be excluded, declared "
                                  "per source"},
                 {"id": "G13", "goal": "The signed artefact",
                  "demonstrates": "assemble a cited, defensible output from the "
                                  "whole-system view"},
             ]},
        ],
        "one_line": "Panoptic exists to answer, by looking, the question every buyer's "
                    "signature depends on: can I defend this? G1 to G12 are the evidence; "
                    "G13 is the output.",
    },
    "standing_watch": "No answer owed; no lane, corpus or commitment changes as a result "
                      "of this note.",
}

# round-trip + asserts
raw = json.dumps(body, sort_keys=True, ensure_ascii=False)
assert "http://" not in raw and "https://" not in raw, "scheme-ful URL literal present"
assert body["request_id"] == "hermes-panoptic-goals@2026-12-18"
assert len(body["product_goals"]["bands"]) == 5
n_goals = sum(len(b["goals"]) for b in body["product_goals"]["bands"])
assert n_goals == 13, n_goals

with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(body, fh, ensure_ascii=False)

# re-read from disk and re-verify
back = json.load(open(OUT, encoding="utf-8"))
assert back == body
print("wrote", OUT, os.path.getsize(OUT), "bytes,", n_goals, "goals")
