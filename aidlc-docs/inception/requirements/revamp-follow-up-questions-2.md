# Revamp — Follow-up Questions, round 2

Your answers to F1, F2, F3, F5 and F7 are clear and are now in `revamp-requirements.md`. Three answers need one more detail, because the resiliency rules require the process to be named or the exemption to have a recorded reason. One answer has a consequence I want you to confirm.

---

## Question G1 (follows F4: change management exempt)
Why is this workload exempt from formal change management? The reason is recorded in the requirements.

A) It is pre-production. Nothing real runs on it yet. Formal change management starts before the first real reseller or ERP goes live

B) It is internal tooling with no external users

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question G2 (follows F8: use our existing resiliency testing practice)
What is the existing practice called, or where is it described?

A) There is no written practice yet. Capture the test scenarios now and run them in the Operations phase

B) Name or link it after the [Answer]: tag (for example a team runbook, a game-day calendar, a Confluence page)

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question G3 (follows F9: use our existing incident response process)
What is the existing incident response process, or where is it described?

A) There is no written process yet. Propose a lightweight one (on-call owner, severity levels, alert routing, post-incident review)

B) Name or link it after the [Answer]: tag (for example PagerDuty service, Opsgenie team, internal on-call runbook)

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question G4 (follows F6 "No rollback for now" and F7 "Direct / in-place")
With no rollback and in-place deployment, a bad release is fixed by deploying a corrected version, and the system may be down until then. I would still write database migrations so they only add things in one release and remove old things in a later one, because that costs nothing now and makes a rollback possible later. Is that acceptable?

A) Yes. Fix forward for now, keep migrations add-then-remove, and revisit rollback before the first real go-live

B) Yes, fix forward, and don't spend effort on migration style either

X) Other (please describe after [Answer]: tag below)

[Answer]: 
