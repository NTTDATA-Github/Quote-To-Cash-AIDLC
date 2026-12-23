---
id: DS-03
title: Missing-mapping outcome styled the same green as success
category: Design
severity: Low
source: UX Audit §21
---

# Missing-mapping outcome styled the same green as success

**Page/component**: Field Mapping sample-result box — `FieldDetail.tsx:153-155`, `.sample` in `Mapping.module.css:332-342`

## Problem
The "With sample order…" box uses the app's success colour tokens (`--sf`/`--sb`) unconditionally, whether it's showing a real calculated value or stating that nothing is mapped at all ("Resellers see no tracking number").

## Why it matters
Green is this app's own colour for "this worked" everywhere else (a passed check, a confirmed order). Using the same colour for "nothing is mapped yet" tells a scanning eye the opposite of what's true, and a field still needing attention visually blends in with ones that don't.

## Recommended fix
Use a neutral or warning tone token for the "nothing mapped" case instead of the success tokens.

## Acceptance criteria
- [ ] A field with no mapping shows a visually distinct (non-success) tone in the sample box
- [ ] A field with a real mapped value keeps the existing success styling
