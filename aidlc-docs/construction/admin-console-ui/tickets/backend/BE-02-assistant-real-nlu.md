---
id: BE-02
title: Replace the assistant's hardcoded keyword matcher with real extraction
category: Backend
severity: Medium
source: UX Audit §16
---

# Replace the assistant's hardcoded keyword matcher with real extraction

**Related**: FE-14 (standardizing the three assistant boxes), BE-08 (the Field Mapping
page's mapping data model this assistant edits doesn't exist on the backend yet — that's
the bigger, prerequisite gap; this ticket is just the NLU step on top of it)

## Problem
The connection-level assistant box's request-understanding step (`ui/src/data/connections/api.ts:118-125`) is a small hardcoded mock: a short keyword list plus a regex requiring the literal word "send" followed by a value at the end of the sentence. A reasonably-phrased real-world request ("SAP keeps rejecting orders with no cost center," with no explicit value named) fails with "The assistant couldn't tell which field and value to send" — not because the request was unreasonable, but because the mock can't handle most natural phrasing.

## Why it matters
This box has the best UX pattern of the three assistant boxes (see FE-14) and is the template the other two should be brought up to. If a real backend inherits this same rigid keyword/regex shape, the whole "describe a change in your own words" promise across the app stays hollow.

## Recommended fix
Replace the keyword/regex matcher with a real extraction step (LLM-backed or otherwise) that can identify the target field and value from natural phrasing, with a graceful fallback prompt when it genuinely can't tell (not just when the user didn't use the magic word "send").

## Acceptance criteria
- [ ] A reasonably-phrased request naming a field and a problem (without the literal word "send" or an exact keyword match) is correctly understood
- [ ] The fallback prompt only triggers when the request is genuinely ambiguous, not whenever it doesn't match the old keyword list
