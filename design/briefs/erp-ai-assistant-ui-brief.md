# UI design brief: AI assistant for ERP configuration

**Audience:** an external design or UI-generation tool with no knowledge of this product.

**Read together with:** `erp-onboarding-ui-brief.md`. That brief explains the product, the
glossary (ERP type, ERP profile, ERP instance, instance override, effective mapping,
canonical field, ERP field), the screens this assistant sits in, and the design system
(section 9). Give both files to the design tool. This file only adds the assistant.

**Status:** proposed. Not built and not a confirmed requirement.

**What to produce:** mock screens, light and dark theme, of the assistant panel in the
situations listed in section 10, using only the design tokens from the onboarding brief.

---

## 1. Purpose

Operators configure ERPs through forms and tables (field mapping, status mapping, errors and
retries, instance overrides). The assistant lets them do the same work by typing what they
want in plain language, for example:

- "For this instance, send the PO number in `custom_ref`."
- "Treat `awaiting_approval` as No change."
- "Send the net line amount: unit price times quantity minus the line discount."

The assistant **proposes** a change to the **draft** configuration. The operator reviews and
accepts it. Every existing safeguard still applies: validation, dry run, and publish by an
approver. The assistant never makes anything live by itself.

## 2. Where the assistant appears

An **"Ask AI"** button (secondary button, Lucide `sparkles` icon plus the text label) in the
page header of these screens. It opens a panel on the right, about 400px wide, beside the
editor, so the operator sees the conversation and the configuration at the same time.

| Screen (from the onboarding brief) | What the assistant can change |
|---|---|
| Add or edit ERP type, steps 3 to 7 (operations, field mapping, status mapping, errors and retries, test) | The ERP type's draft profile |
| Instance overrides editor | That instance's draft overrides only |
| ERP type detail, instance detail, version compare | Nothing. Questions and explanations only. |

The panel header shows **what the assistant will change**, as a scope line, for example
"Changes go to: Acme ERP, draft v4" or "Changes go to: Acme ERP, Contoso production,
overrides draft v3". If no draft exists, show "Read only. Start a draft to make changes."
with a "Start draft" button.

## 3. What operators can ask

Design the empty panel with a few suggestion chips taken from these categories.

| Category | Example request | The assistant replies with |
|---|---|---|
| Change a field mapping | "Send `client_reference` to `custom_ref` for this instance." | A proposed change |
| Add or change status rules | "Map `awaiting_approval` to No change and `shipped` to Confirmed." | A proposed change |
| Calculated value | "Requested date is the scheduled date minus 2 business days." | A proposed change with test examples |
| Value map | "Send `PHYSICAL` as `product` and `LICENSE` as `service`." | A proposed change |
| Error rules | "If the ERP returns error code `CREDIT_HOLD`, reject the order and tell the reseller to contact their account manager." | A proposed change, including the reseller message |
| Bulk change | "Map every unmapped field that starts with `x_` to nothing, and list them." | A proposed change with many rows |
| Explain | "Why did the dry run fail on List deliveries?" / "What does this instance do differently from the standard?" | A plain-language answer, with links that jump to the rows involved |
| Find | "Which instances map `ship_to` differently?" | An answer with a list of links |

## 4. Anatomy of the conversation

### 4.1 Messages

- Operator messages: right-aligned, plain text.
- Assistant messages: left-aligned, labelled "AI assistant" with the `sparkles` icon. No
  avatar, no gradient, no special colour. Panels follow the design system (surface-raised,
  1px line border).
- Field names, paths, values and expressions are shown in mono.
- Mentions of a row ("`client_reference` → `custom_ref`") are links. Clicking one scrolls
  the editor to that row and highlights it.

### 4.2 Proposed change card

Each change the assistant suggests is shown as a card inside its reply. A reply can hold
more than one card. Each card has:

1. **Title** in plain words, e.g. "Send the PO number in `custom_ref`".
2. **Scope badge:** "ERP type draft v4" or "Instance overrides draft v3".
3. **Summary:** one or two sentences restating what will happen, in business terms, e.g.
   "For Contoso production only, the reseller's PO number will be sent in `custom_ref`.
   `client_order_ref` will no longer be sent for this instance."
4. **Changes list:** one row per change, each marked with a word and a symbol: **Added**,
   **Changed**, **Removed**. Show before and after values for Changed.
5. **Dry-run result** for each affected operation: pass, warning or fail badge, plus the
   value the change produces from the sample data, e.g. "`custom_ref` = `PO-10422`".
6. **Test examples** (always for calculated values, optional otherwise), see section 6.
7. **Warnings**, if any, e.g. "3 orders already sent used the old mapping. They are not
   affected."
8. **Actions:**
   - **Apply to draft** (primary). Disabled with a reason if validation or the dry run fails.
   - **Edit before applying**: opens the change in the normal editor, pre-filled.
   - **Reject**: asks an optional "What was wrong?" which the operator can use to continue
     the conversation.

After Apply:

- The card shows "Applied to draft" (success badge) and an **Undo** link.
- The affected rows in the editor show a small "Changed by AI assistant" label until the
  draft is published.
- Nothing is live. The operator still publishes through the normal review step.

### 4.3 Clarifying questions

When a request is ambiguous, the assistant asks before proposing anything. It shows the
options as buttons, plus a free-text reply. Example:

> "Net line amount" can mean two things. Which one do you want?
> [Before tax: unit price × quantity − discount] [After tax: including the line's tax rates]

The assistant must ask, rather than guess, whenever a change affects money, quantities,
dates or the order status.

## 5. Rules the assistant follows (show them in the UI where they apply)

1. **Draft only.** It changes only the draft named in the scope line. It cannot publish,
   roll back, activate or pause an instance. Those buttons stay in the normal screens.
2. **Same limits as the screen it is on.** In the instance overrides editor it can change
   only mapping differences (onboarding brief section 5b, tier 2). It cannot change the API
   style, paths or error rules, which are set on the ERP type, and says so with a link to the
   ERP type. It does not change the login method or instance settings either: those are in
   the instance's connection details, which the operator edits by hand because they involve
   secrets. It says so with a link there.
3. **No invented fields.** It uses only canonical fields, ERP fields found in sample
   responses, and the allowed transforms. If a field is not in the samples, it says so and
   asks for a sample that contains it.
4. **No secrets.** It cannot see or set passwords, keys or tokens. If an operator pastes
   something that looks like a secret, the message is masked (`••••`) before it is sent or
   stored, and the assistant replies: "That looks like a secret. I've hidden it. Enter
   secrets in the instance's connection details instead."
5. **No outside data.** It cannot use information the order and the ERP responses do not
   contain, such as today's exchange rate or a price list from another system. It says what
   is missing instead of guessing.
6. **Read-only users** can ask questions and get explanations, but cards show no Apply
   button, only "You can't change this configuration. Ask an integration operator."
7. **Reseller safety.** If it writes a reseller-facing error message, the message must not
   mention an ERP name, instance or ERP ID. The card shows a warning if it does.

## 6. Calculated value (new transform)

A field whose value is computed from other fields. It can be created by hand in the field
mapping editor, but usually comes from the assistant.

### 6.1 What a calculated value contains

| Part | Shown as | Notes |
|---|---|---|
| Description | Plain sentence, required | e.g. "Unit price × quantity − line discount" |
| Inputs | List of fields used, as links | Only canonical fields or sample ERP fields |
| Result type | Text, Number, Money, Date, Yes/No | Money keeps the order's currency |
| Rounding | For Number and Money: decimal places, rounding mode (half up, half even, down) | Always explicit, never implied |
| When an input is missing | Reject the order / Use a default value / Leave the field empty | Default: Reject the order |
| Expression | Mono text, under an "Advanced" toggle, editable | The rule in a small, safe expression language. Most operators never open it. |
| Test examples | Table, see 6.2 | At least two, required before Apply |

The expression language can only compute a value. It cannot call other systems, read files,
change data or see secrets, and it stops after a short time limit. Say this in a hint next
to the Advanced toggle: "Calculations only. A calculation cannot call other systems or change
data."

### 6.2 Test examples table

| Column | Content |
|---|---|
| Inputs | Each input field and its value, mono |
| Expected | The value the operator expects |
| Actual | What the calculation produces |
| Result | Passed (success) or Failed (danger), with the difference |

- The assistant proposes examples, including at least one edge case (zero, missing value,
  largest discount).
- The operator can edit the expected values and add rows.
- Examples are saved with the configuration and run again on every later change and every
  dry run. A later change that breaks one shows it as a blocking check at publish.

### 6.3 Example (fictional)

Request: "Send the net line amount: unit price times quantity minus the line discount,
2 decimals."

- Description: Unit price × quantity − line discount, rounded to 2 decimals, half up.
- Inputs: `lines[].unit_price`, `lines[].quantity`, `lines[].line_discount`.
- Result type: Money. When the discount is missing, treat it as 0. When the price or quantity
  is missing, reject the order. (The assistant asked about both before proposing.)
- Test examples:

| Unit price | Quantity | Discount | Expected | Actual | Result |
|---|---|---|---|---|---|
| 10.00 USD | 3 | 2.00 USD | 28.00 USD | 28.00 USD | Passed |
| 19.99 USD | 1 | none | 19.99 USD | 19.99 USD | Passed |
| 4.335 USD | 2 | 0.00 USD | 8.67 USD | 8.67 USD | Passed |

## 7. Data shared with the AI

- When the panel is first opened on a screen, show a one-time notice: "To answer, the
  assistant reads this configuration and the sample responses on this screen. Secrets are
  never shared." with a "Got it" button.
- Secrets are masked before anything is sent.
- Whether customer data in sample responses (names, addresses) is masked before it is sent
  is an open question (section 11).

## 8. History and audit

- The conversation is kept with the draft, so another operator who opens the draft sees how
  it was changed.
- In version history (onboarding brief 7.10), every change applied from the assistant shows
  "via AI assistant", the operator's original request text, and who clicked Apply.
- Rejected proposals are kept in the conversation but are not part of the configuration.

## 9. States to design

| State | What the panel shows |
|---|---|
| Empty | Short intro ("Describe the change you want. I'll propose it for you to review.") and 4 suggestion chips |
| Working | The operator's message, then a "Working on it" line with a cancel link. No spinner animation beyond the design system's rules. |
| Proposal ready | Reply with one or more change cards |
| Proposal fails validation | Card with a danger callout, e.g. "This change leaves `erp_customer_id` unmapped, and the ERP needs it." Apply is disabled. The assistant offers a fix. |
| Dry run fails | Card with the failing operation and the error, Apply disabled |
| Draft changed since the proposal | Warning on the card: "The draft changed after this was proposed." with a **Refresh proposal** button. Apply is disabled until it is refreshed. |
| Draft locked by someone else | "Sam is editing this draft. You can ask questions, but not make changes." |
| Refusal | Plain explanation and what to do instead (see example 10.4) |
| Assistant unavailable | "The assistant is not available right now. You can still edit by hand." The editor stays fully usable. |
| Read-only user | Answers only, no Apply buttons, with the reason |

## 10. Screens to mock (fictional data)

1. **Instance overrides editor with the panel open**, after the request "For this instance,
   send the PO number in `custom_ref`". Show one change card with a passing dry run, and the
   editor behind it with the affected row highlighted.
2. **Field mapping editor with a calculated value**, after the example in 6.3. Show the
   clarifying question first (one frame), then the card with the test examples table (second
   frame), then the calculated value's detail in the editor's side panel with Advanced open
   (third frame).
3. **Status mapping step**, after "Map `awaiting_approval` to No change and `shipped` to
   Confirmed". Show two Added rules and the coverage panel now showing no unmapped values.
4. **Refusal**, after "Convert all prices to EUR at today's rate". The assistant replies:
   "I can't do that. Orders don't contain an exchange rate, and the assistant can't fetch one
   from another system. If the ERP returns a rate in its responses, I can use that field.
   Otherwise this needs a rate source added to the product."
5. **Explain**, after "What does this instance do differently from the standard?". A short
   list of the 4 differences, each a link to its row.
6. **Draft changed since the proposal** state, and **Assistant unavailable** state.

## 11. Open questions for product sign-off

1. Which expression language is used for calculated values (JSONata or CEL are the
   candidates)? The UI does not depend on the choice.
2. Should customer data in sample responses be masked before it is sent to the AI provider?
3. Can one reply apply several changes with a single "Apply all", or must each card be
   applied separately (the brief assumes separately, plus an optional "Apply all" that is
   disabled when any card fails)?
4. Do read-only users (order operations) get the assistant at all?
5. How long is conversation history kept after a draft is published?
