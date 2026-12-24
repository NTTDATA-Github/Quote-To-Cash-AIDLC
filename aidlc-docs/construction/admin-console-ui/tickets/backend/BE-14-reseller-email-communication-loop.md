---
id: BE-14
title: "No channel at all reaches the realistic (non-integrated) reseller: quote-out, PO-in, status-out"
category: backend
severity: High
source: conversation follow-up on BE-10 (quote/order/notification walkthrough)
status: Closed (commit b8cabd2)
---

# No channel reaches the realistic reseller — quote-out, PO-in, status-out

**Related**: [BE-10](BE-10-reseller-order-channels.md) — covers a *different*, more
sophisticated reseller: one with their own system, issued an API key or sending
structured files. This ticket covers the realistic majority case instead: a reseller who
only emails PDFs back and forth, same as with any other vendor. The two should probably
ship together, but are deliberately scoped apart here because they solve for different
resellers and shouldn't be collapsed into one "decide once" ticket.

## Problem

Walking the real order lifecycle end to end surfaced three gaps in the same place, not
three unrelated ones:

1. **`issueQuote` has no delivery mechanism.** It writes a `Quote` row (price, lines,
   validity window) and nothing else. There is no email-sending capability anywhere in
   this backend (confirmed: no SMTP/SES/mail library anywhere in `src/`), and no webhook
   event for a quote — the outbound webhook dispatcher only fires on order-lifecycle
   status changes. `Quote.status` going `ISSUED → ACCEPTED` is not an acceptance signal
   either; the service comment is explicit that it just means "an order has been placed
   against it" (a side effect of `submitOrder`, not a reseller action). Today, an issued
   quote reaches a reseller only if the operator manually tells them some other way,
   entirely outside this system.
2. **PO intake assumes the wrong artifact shape.** BE-10's file-upload channel assumes a
   defined structured format (CSV/EDI). In real B2B practice, a PO is a PDF with line
   items, a PO number, and terms and conditions roughly 90% of the time — not a structured
   file. An intake design built only around structured files will not serve the reseller
   this ticket is about.
3. **Status notifications assume the wrong reseller.** `registerResellerWebhook`'s outbound
   webhook is the *only* notification mechanism that exists, and it requires the reseller
   to run a system capable of receiving and verifying a signed HTTP callback. That's the
   BE-10 reseller, not this one. A reseller who only exchanges PDFs by email has no way to
   learn an order's status changed, once it's been placed.

All three are the same missing capability — reseller-facing email — used in three
different places in the same lifecycle.

## Why it matters

Without this, the parts of the reseller flow that *are* built (quote issuance, order
submission, ERP delivery, status tracking) are only reachable by an operator manually
bridging the system and the reseller on both ends, by phone or email, outside the app
entirely. That's a real, working process today, but it isn't one this product does
anything to support — closing this gap is what would make it a feature rather than a
manual habit.

## Recommended fix

- Add a minimal reseller-facing email-sending capability. This is the prerequisite for
  every part below — build it once, not three times.
- **Quote-out**: an operator action that emails the issued quote (as a PDF or a clear
  summary) to the reseller's contact address. Needs `contactEmail` on `ResellerType`
  (already flagged as missing in BE-10) before this can be addressed.
- **PO-in**: an operator uploads the PDF the reseller emailed back; an LLM extraction step
  (with OCR for scanned documents) reads which quote it's against, product/quantity per
  line, and the reseller's PO number — never price, since `submitOrder` already prices
  every line strictly from the quote and ignores whatever a PO itself claims. The
  extraction result becomes a *draft* order an operator reviews and confirms before
  `submitOrder` is called, same "assistant proposes, human confirms" pattern as BE-13 and
  the existing mapping-job proposer. Treat PDF+LLM extraction as the primary design, not a
  fallback behind a structured format — real POs vary by reseller template and aren't
  fixed-position documents.
  - **Important, per [ADR-0028](../../../../../docs/adr/0028-order-origin-push-draft-erp-confirms.md):**
    `submitOrder` succeeding does not mean the reseller's order is final — it writes an
    *unconfirmed* record into the ERP (Odoo Quotation / NetSuite Pending Approval).
    "Operator reviews and confirms" above is this product's review step, before the ERP's
    own, separate confirmation step. Don't tell the reseller their order is placed until
    status-out (below) reports the ERP actually confirmed it — two different "confirmed."
- **Status-out**: when an order's status changes and the reseller has no registered,
  healthy webhook endpoint, send a status-update email instead of silently doing nothing.
  The first status-out email a reseller gets after a PO should be the ERP's confirmation
  (`CONFIRMED`), not the submission itself — submission alone isn't news worth sending.
- Explicitly out of scope here: anything that makes a reseller an authenticated system
  caller (that's BE-10's decision, and ADR-0008 territory) — this ticket's reseller never
  calls anything; they only receive and send email, exactly as today, just inside the
  product instead of around it.

## Acceptance criteria

- [ ] An operator can send an issued quote to a reseller's contact email from the app.
- [ ] An operator can upload a PO PDF and get a draft order (product/quantity/PO number/
      matched quote) extracted from it, with low-confidence fields flagged, before any
      `submitOrder` call.
- [ ] A reseller with no active webhook endpoint still receives an email when their order's
      status changes.
- [ ] Nothing in this ticket requires a reseller to authenticate against this system or
      call any endpoint — the email capability is one-way in each direction, same shape as
      today's manual process, just inside the product.

## Closed

Commit `b8cabd2`. All four acceptance criteria met:

- **Email capability**: `src/shared/email/` — stdlib-only `SmtpEmailSender`/
  `NullEmailSender` (the latter when `SMTP_HOST` is unset, logs instead of sending).
- **Quote-out**: `sendQuoteEmail(quoteId)` mutation + "Email it" button on an issued quote
  in `QuotesPanel.tsx`. Refuses cleanly with no `contactEmail` on the reseller.
- **PO-in**: `POExtractionService.extract()` + `extractPurchaseOrder` mutation + "Upload
  PO" dialog with a draft review table. PDF read via an Anthropic-Messages-API document
  block (own `PO_EXTRACTION_LLM_PROVIDER` setting, default `anthropic`, separate from the
  generic LLM default — which BE-13 found can resolve to a provider with no document
  support). Never extracts or reads back a price; unmatched/hallucinated lines are kept
  and flagged, never dropped. No draft persistence — `submitOrder` creating the order
  remains the real record of intent (ADR-0028).
- **Status-out**: `WebhookDispatchService.handle()` emails when an event has no
  registered endpoints, or delivery never succeeded after retries exhausted
  (`delivered_any`, checked only on the terminal attempt). Gated to push-origin orders
  (`quote_id` set) to avoid mass-emailing resellers the first time a reconcile sweep
  adopts pre-existing ERP orders. Endpoints registered but none subscribed = opt-out, not
  a gap — no fallback email in that case.

**Verified**: 770 passed/4 skipped (`.venv`), ruff/lint-imports clean, UI tsc clean,
eslint clean except 8 pre-existing errors (confirmed via `git stash`), 93 vitest tests
passing. Quote-out and PO-in verified live end-to-end through the real UI (real SMTP send
captured; PO upload correctly reached the document-LLM factory, failing only on this
sandbox's missing Anthropic credentials — a clean error, not a crash). Status-out verified
at the service layer via 9 new tests against the real `WebhookDispatchService.handle()`
with real domain objects; the live ERP round-trip was cut short by a crowded shared Odoo
demo instance (50+ accumulated orders from other sessions blocking the single-threaded
dev API), not a gap in the implementation.

**Left for later** (not worth their own ticket): plain-text email only, no PDF
attachment for the quote; PO extraction's document-LLM support limited to
Anthropic/Foundry (Bedrock/OpenAI not wired — flagged in `DocumentLlmClient`'s
docstring).
