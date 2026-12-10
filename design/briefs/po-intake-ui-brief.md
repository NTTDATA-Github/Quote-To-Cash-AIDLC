# UI design brief: purchase order intake by configuration

**Audience:** an external design or UI-generation tool with no knowledge of this product.

**Read together with:**

- `erp-onboarding-ui-brief.md`: product context, glossary, canonical order fields
  (section 6), editor patterns (field mapping editor, version history, dry run) and the
  design system (section 9). This brief reuses all of them.
- `erp-ai-assistant-ui-brief.md`: the AI assistant panel, which is also available on the
  screens in this brief.

**Status:** proposed. Not built and not a confirmed requirement. It also needs a product
decision: today the product reads orders that already exist in the ERP and does not create
new ones from outside (section 12).

**What to produce:** mock screens for the operator admin, light and dark theme, plus one
reseller portal screen (7.8), using only the design tokens from the onboarding brief.

---

## 1. Purpose

Resellers buy from the supplier by sending a **purchase order (PO)**. Each reseller does it
differently. One sends JSON from its own system, another sends an Excel sheet, a third has
an ERP that can send events. The portal turns each PO into a **sales order** in the
supplier's ERP, through the ERP connection described in the onboarding brief.

The goal is that each sender is **set up once**:

1. The sender sends one sample PO.
2. The AI proposes how to read it (the **sender profile**).
3. An operator reviews, corrects and publishes the profile.

After that, every PO from that sender is read **by the published configuration, with no AI
per document**, and becomes an order automatically when every check passes. Anything that
does not fit goes to an operator's review queue with the exact reason.

## 2. Glossary (adds to the onboarding brief's glossary)

| Term | Meaning |
|---|---|
| **Purchase order (PO)** | The reseller's order document, in the reseller's own format. It becomes a sales order in the supplier's ERP. |
| **Sender** | A reseller that sends POs, through one channel and one format. A reseller can have more than one sender, e.g. "Contoso, API JSON" and "Contoso, emailed Excel". |
| **Channel** | How POs arrive: Intake API, ERP events, or Read from the reseller's ERP (section 4). |
| **Format** | The file or message type: JSON, XML, CSV, Excel, PDF (section 5). |
| **Sender profile** | The configuration for one sender: how to read the format, the field mapping to canonical order fields, product cross-reference, defaults and checks. Versioned, like an ERP profile. |
| **Product cross-reference** | A table per reseller from the reseller's own product code or description to our product. Confirmed once, then reused for every PO. |
| **Intake** | One received PO and its processing record, from arrival to order created or rejected. |
| **Review queue** | Intakes that need an operator before they can become orders. |
| **Auto-create** | A sender setting. When on, an intake that passes every check becomes an order without an operator. |

## 3. Users

| Role | What they do here |
|---|---|
| Integration operator | Sets up senders and their profiles, works the review queue |
| Integration approver *(proposed)* | Publishes sender profiles and turns auto-create on or off |
| Order operations | Works the review queue, cannot change profiles |
| Reseller | Sees only their own POs and their status in the reseller portal (7.8). Never sees ERP names, instances or ERP IDs. |

## 4. Channels (the sender's choice)

| Channel | How it works | What the operator configures |
|---|---|---|
| **Intake API** | The sender's system posts each PO to our API, authenticated as that reseller's API client. The request body is the PO in the agreed format. | Which API client is this sender; accepted format |
| **ERP events** | The reseller's ERP sends an event (webhook) when a PO is created. The event carries the PO, or an ID we then fetch. | Signing secret check; where the PO is in the event; fetch request if needed |
| **Read from the reseller's ERP** | We connect to the reseller's ERP, like any ERP instance in the onboarding brief, and read new POs on a schedule. | The ERP instance; the "List new purchase orders" request; how often |

Whatever the channel, each PO goes through the same sender profile and the same checks.

The Intake API answers every request with an **intake ID** and a status. Later status
changes can reach the sender through the reseller's existing webhook endpoints.

## 5. Formats

| Format | Learned from one sample? | How each later PO is read |
|---|---|---|
| JSON, XML | Yes, if the sample has every field and at least two lines | By the profile: fields picked from a tree (same picker as the onboarding brief) |
| CSV | Yes | By the profile: header row, separator, column per field |
| Excel (.xlsx) | Yes, if the sender always uses the same template | By the profile: sheet, header row, column per field, where the header fields are (cell or label) |
| PDF from a system, fixed layout | Partly | By the profile, using labels and positions. Low-confidence fields go to review. |
| Scanned PDF, photo | No | AI reads each one. **Every intake goes to review.** Auto-create is not allowed. *(proposed: not in the first release)* |

The screens should steer operators toward JSON, XML, CSV or Excel. Show a hint when a PDF
sender is set up: "PDFs are read less reliably. Ask the sender for JSON, CSV or Excel if
they can."

## 6. What a PO is mapped to

The target is the canonical order from the onboarding brief, section 6.1 and 6.2. The usual
PO fields map like this. The UI should offer these first.

| PO usually has | Canonical field | Note |
|---|---|---|
| PO number | `client_reference` | Also used for the duplicate check (8.4) |
| PO date | *(kept on the intake)* | Shown in review, not sent to the ERP |
| Buyer / bill-to | *(checked, not mapped)* | Must match the sender's reseller. A mismatch goes to review. |
| Ship-to address or code | `ship_to` | Matched to a known address, or a default from the profile |
| End customer | `parties.end_customer_name` | Optional |
| Quote reference | `parties.quote_id` | Optional; enables the price check against the quote |
| Line: product code or description | `lines[].product_key` | Through the product cross-reference (7.4) |
| Line: quantity | `lines[].quantity` | |
| Line: unit | `lines[].unit_of_measure` | Value map, e.g. `EA` → `Unit` |
| Line: unit price | `lines[].unit_price` | Checked against the quote or catalog (8.4) |
| Line: requested date | `lines[].scheduled_date` | |
| Currency | money currency | Default from the profile if missing |
| Anything else | *(not used)* | Listed as "Not used" in the profile. Never sent anywhere. |

The customer (`erp_customer_id`) and which ERP receives the order are **not read from the
PO**. They come from the reseller's verified customer link and the existing routing rules.
This means a PO can never send an order to another reseller's customer.

## 7. Screens

All operator screens go in the operator admin under a new sidebar group **Purchase
orders**, with two items: **Review queue** and **Senders**.

### 7.1 Senders list (`/admin/po-senders`)

- Page header "Senders", primary button "Add sender".
- Tiles that filter: Active, Onboarding, Paused, Needs review (count of intakes waiting).
- Table columns: Reseller, Sender name, Channel, Format, Profile version (mono), Auto-create
  (On / Off), Last PO received (mono timestamp), Waiting for review (number,
  right-aligned), Status badge.
- Empty state: "No senders yet. Add one when a reseller starts sending purchase orders."

### 7.2 Add sender (wizard, `/admin/po-senders/new`)

Left-side stepper, autosaved draft. The AI assistant panel is available on steps 3 to 6.

1. **Reseller and channel.** Pick the reseller. Only resellers with a verified customer link
   can be chosen. Otherwise show "This reseller has no verified customer link yet." with a
   link to the reseller. Then pick the channel (section 4) and fill in its settings.
2. **Sample.** Upload or paste one sample PO, or "Use the last PO received" for API and
   event channels. Show the detected format and file checks (8.5) as a checklist. If the
   sample has only one line, warn: "Send a sample with at least two lines so line fields
   can be found reliably."
3. **Reading the document.** The AI's first proposal, shown in a two-pane layout:
   - Left: the sample. JSON and XML as a tree. CSV and Excel as a grid with sheet tabs. PDF
     as the page.
   - Right: the extracted values, grouped as Header and Lines.
   - Clicking a value highlights where it came from on the left, and the reverse.
   - Settings by format: list path (JSON/XML); separator and header row (CSV); sheet,
     header row and header-field cells (Excel); labels and regions (PDF).
4. **Field mapping.** The field mapping editor from the onboarding brief (7.5), with the PO
   field list in section 6 offered first. Sources are picked in the sample on the left, not
   typed. The "Not used" panel lists every sample field that nothing reads.
5. **Products.** The product cross-reference for this reseller (7.4), pre-filled with the
   sample's lines. Each line shows the AI's suggested match with a confidence level (High,
   Medium, Low). Every line must be confirmed or matched by hand before publishing.
6. **Defaults and checks.**
   - Defaults: currency, ship-to, unit.
   - Checks (8.4): price tolerance (e.g. ±2% of the quote or catalog price), maximum
     quantity per line, duplicate check key (PO number by default), what to do with an
     unknown product (send to review, the only option in the first release).
7. **Test.** Run the profile on the sample, and on any extra samples the operator adds.
   Show the order that would be created, the result of every check, and pass, warning or
   fail badges. Nothing is created.
8. **Review and publish.** Summary, version note, "Publish v1". After publishing, the
   sender status is **Active** with auto-create **Off**.

### 7.3 Sender detail (`/admin/po-senders/:id`)

- Header: reseller, sender name, channel, format, status, profile version, auto-create
  switch (approver only, see 8.3).
- Tabs:
  - **Recent POs:** the sender's intakes with status.
  - **Profile:** read-only view of the mapping, with "Edit" (opens a new draft).
  - **Products:** the cross-reference (7.4).
  - **Connection:** for the API, the endpoint, accepted content type and API client name,
    plus a copyable example request. For events, the endpoint and the signature check. For
    reading the reseller's ERP, the ERP instance and schedule.
  - **Versions:** version history and compare (onboarding brief 7.10).
- Actions: Pause (stops creating orders; POs received while paused go to the review queue),
  Resume.

### 7.4 Product cross-reference (`/admin/po-senders/:id/products`)

- Table: Reseller's code (mono), Reseller's description, Our product (picker with search),
  Unit conversion (e.g. "1 box = 12 units"), Confirmed by, Confirmed on.
- Rows added from the review queue appear here automatically once confirmed.
- Filter: Unconfirmed suggestions only.
- A product that is no longer sold shows a danger badge "Not available", and POs using it
  go to review.

### 7.5 Review queue (`/admin/po-intake`)

- Tiles that filter: Needs review, Rejected today, Created today, Duplicates.
- Table columns: Received (mono timestamp), Reseller, Sender, PO number (mono), Lines
  (number), Total (money, right-aligned), Reason (short text, e.g. "2 unknown products"),
  Status badge.
- Sorted oldest first. Show how long the oldest intake has waited.

### 7.6 Intake detail and review (`/admin/po-intake/:intakeId`)

The most important screen. Two panes:

- **Left: the PO as received.** Same viewers as 7.2 step 3. Values the profile read are
  outlined. Clicking one selects the matching field on the right.
- **Right: the order to be created.** Header fields and a lines table, each field showing
  its value, where it came from and, for AI-read PDFs, a confidence level.
- **Issues list** at the top of the right pane. Each issue says what is wrong and what to
  do, and links to the field:
  - "Line 3: product `CT-88-B` is not in Contoso's cross-reference. Match it to one of our
    products."
  - "Line 1: unit price 41.00 USD is 9% above the quote price 37.50 USD. The limit is 2%."
  - "PO number `PO-10422` was already received on 3 March. This looks like a duplicate."
- **Actions:**
  - **Fix value:** edit a field for this intake only.
  - **Match product:** pick our product. A checkbox, ticked by default, saves it to the
    cross-reference.
  - **Update the profile:** opens a draft of the sender profile with this PO as the sample,
    for when the sender has changed their format. After publishing, offer "Reprocess this
    PO".
  - **Create order** (primary): enabled only when no blocking issue remains.
  - **Reject:** requires a reason in reseller-safe words. The reseller sees the reason. The
    message field warns if it mentions an ERP name or ID.
  - **Mark as duplicate.**
- After **Create order**, show the new order's number with a link to the operator order
  detail, and the order's status.

### 7.7 Auto-create switch (part of 7.3)

- Shown as a switch with its state as text ("Auto-create is off").
- Turning it on needs the approver role and a clean run: by default the last **10**
  consecutive intakes needed no fixes *(proposed number)*. Until then the switch is
  disabled with the reason, e.g. "6 of 10 clean POs so far."
- The switch is never available for scanned PDFs and photos.
- When a published profile changes, auto-create turns off until the clean run is reached
  again *(proposed)*.

### 7.8 Reseller portal: Purchase orders (`/purchase-orders`)

The only reseller-facing screen in this brief. It follows the reseller portal rules: no ERP
name, instance or ERP ID, and the exact lifecycle words.

- Table: PO number (mono), Received (mono timestamp), Lines, Status, Order (link to the order
  once created).
- PO statuses shown to resellers: **Received** (progress), **In review** (warning, "We are
  checking this purchase order"), **Order created** (success), **Rejected** (danger, with the
  operator's reason).
- Optional upload button for resellers who send files by hand *(proposed)*.
- Empty state: "No purchase orders yet."

## 8. Behavior rules

### 8.1 Intake statuses (operator view)

| Status | Badge role | Meaning |
|---|---|---|
| Received | progress | Arrived, being read |
| Needs review | warning | A check failed or a value is uncertain. Waiting for an operator. |
| Order created | success | Became an order. The order then follows the normal lifecycle: Submitted, Validated, Sent to ERP, Confirmed, Fulfilled, Closed. |
| Rejected | danger | Refused, with a reason the reseller can see |
| Duplicate | neutral | Same PO already received. No order created. |
| Failed | danger | Could not be read at all (corrupt file, wrong format, failed file checks) |

### 8.2 Profiles

The same rules as ERP profiles in the onboarding brief, section 8: draft then publish,
versions are read-only, one draft at a time, rollback creates a new version, and each intake
records which profile version read it. Show it on the intake detail page as "Read with
Contoso API JSON v3".

### 8.3 What happens to each PO

1. Arrives on a channel. The file checks run (8.5).
2. Is read with the sender's published profile. **No AI is used** for JSON, XML, CSV or
   Excel.
3. The business checks run (8.4).
4. If every check passes and auto-create is on, the order is created. Otherwise the PO goes
   to the review queue.

### 8.4 Business checks (always on, in this order)

1. The sender is the reseller it claims to be: authenticated API client or verified event
   signature, and the bill-to matches.
2. Not a duplicate: the PO number has not been used by this reseller before.
3. Every product resolves through the cross-reference and is available.
4. Quantities are positive and within the per-line maximum.
5. Prices are within the tolerance of the quote, or of the catalog if there is no quote.
6. Ship-to resolves to a known address or the profile's default.
7. Currency is one the reseller is allowed to use.

### 8.5 File and input safety (show results in 7.2 step 2 and on the intake detail page)

- The sender is authenticated before anything is read.
- Size limit per file *(proposed: 10 MB)*, rate limit per sender.
- The real file type is checked from its content, not its name.
- Malware scan.
- Excel macros and embedded objects are never run. XML external entities are blocked. Zip
  bombs are rejected.
- Text inside a PO is data, never an instruction. Where AI reads content (the onboarding
  sample and PDFs), it can only return values in a fixed shape. It cannot create orders,
  publish anything or call other systems. Our own checks validate every value it returns.
- If a document contains text that looks like instructions to an AI (for example "ignore
  your instructions"), the intake goes to review with the issue "This document contains
  text that looks like instructions. It was ignored." *(proposed)*

## 9. States to design

- Empty: no senders, empty review queue ("Nothing to review").
- Loading for lists and the document viewer.
- Sample failed the file checks (step 2), with what to do.
- AI proposal not available: "The assistant could not read this sample. You can map it by
  hand."
- Intake Failed (unreadable file), with what to do and a "Ask the sender to resend" hint.
- Sender paused: banner on sender detail, and intakes routed to review.
- Read-only role: review actions limited to what the role allows, with the reason.

## 10. Screens to mock (fictional data)

1. Senders list with four senders on different channels and formats.
2. Add sender, step 3 (reading the document) for an Excel sample, value-to-cell highlighting
   visible.
3. Add sender, step 5 (products), with AI suggestions at mixed confidence.
4. Review queue with a mix of statuses.
5. Intake detail for a JSON PO with two issues: an unknown product and a price outside
   tolerance.
6. Intake detail for a PDF PO with per-field confidence.
7. Sender detail, Connection tab, for the Intake API, with the copyable example request.
8. Auto-create switch disabled ("6 of 10 clean POs so far") and enabled.
9. Reseller portal Purchase orders page.

Use fictional resellers, e.g. "Contoso Supplies" and "Fabrikam Retail", with made-up PO
numbers, product codes and prices.

## 11. Out of scope

- Sending order confirmations or invoices back to the sender in their own format.
- Changes to the order lifecycle after the order is created.
- Email as a channel *(possible later)*.

## 12. Open questions for product sign-off

1. **Product decision.** Today (ADR-0019) the product reads orders that already exist in the
   ERP and does not create orders from outside. This feature creates them. It needs a new
   decision record.
2. Are scanned PDFs and photos in the first release?
3. How many clean POs before auto-create can be turned on (proposed 10)?
4. Is the price tolerance set per sender, per reseller, or globally?
5. Can resellers upload files by hand in the reseller portal, or only send them from their
   systems?
6. Who can reject a PO: any operator, or only integration operators?
