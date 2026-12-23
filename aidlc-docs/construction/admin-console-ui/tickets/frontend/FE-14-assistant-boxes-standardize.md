---
id: FE-14
title: Standardize the three "assistant" boxes and remove orphaned copy
category: Frontend
severity: Medium
source: UX Audit §16
---

# Standardize the three "assistant" boxes and remove orphaned copy

**Page/component**: ERP type Overview ("Draft it"), ERP connection detail ("Propose change"), Field Mapping's side panel ("Send")

## Problem
The three boxes behave in three different ways. The connection-level box has the best pattern: an inline proposal, three named checks, and "Add as a change" / "Discard" buttons, resulting in a labelled, reversible pending entry. Overview's box and Field Mapping's chat panel instead draft a change and redirect to the still-unbuilt JSON page (see FE-03) rather than reviewing inline. Field Mapping's chat panel does show a "Talking about: …" scope line, but a user still can't tell whether the resulting change applies to one field, the whole type, or something narrower. Separately, fixture data still contains an orphaned line of copy ("…or describe it below") referring to a per-field assistant box that was removed from the page during an earlier revamp.

## Why it matters
A user who learns the good pattern from the connection-level box has no reason to expect the other two to behave worse, not just differently.

## Recommended fix
Bring Overview's and Field Mapping's boxes up to the connection-level box's standard (inline proposal, named checks, accept/discard) instead of a JSON redirect — this folds in naturally once FE-03 ships. Remove or update the orphaned "describe it below" copy in `ui/src/data/mapping/fixtures.ts:190,409`.

## Acceptance criteria
- [ ] Overview's and Field Mapping's assistant boxes show an inline review (summary, checks, accept/discard) instead of redirecting to JSON
- [ ] The orphaned "describe it below" copy is removed or points to something real
- [ ] Field Mapping's chat panel states whether the proposed change applies to the field, the type, or the connection
