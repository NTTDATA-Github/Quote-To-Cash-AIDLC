# ERP Order Portal: colours, themes and UI rules

One reference for designing pages. Values are copied from the product's live tokens
(`ui/src/styles/ds/tokens.css`). If the two ever differ, that file wins.

Character: dense, data-first, calm. Neutral grey-blue surfaces, one teal brand colour, and
colour used almost only to carry meaning (status, source, focus).

---

## 1. Colours

### 1.1 Surfaces, lines and text

| Token | Light | Dark | Use |
|---|---|---|---|
| `surface` | `#f7f9fc` | `#0d1017` | Page background |
| `surface-raised` | `#ffffff` | `#1f2530` | Panels, cards, inputs, menus |
| `surface-sunken` | `#eef1f6` | `#161b25` | Table headers, code blocks, request preview, hover |
| `line` | `#e1e4ea` | `#262d3a` | Dividers, panel borders, table rows |
| `line-strong` | `#c3c9d3` | `#39414f` | Input and button borders (3:1 contrast) |
| `ink` | `#141821` | `#eef1f6` | Main text |
| `ink-muted` | `#5c6270` | `#9aa3b2` | Secondary text, hints, column headers |

### 1.2 Brand and accent

| Token | Light | Dark | Use |
|---|---|---|---|
| `brand` | `#0d6e63` | `#2fd4c4` | Primary button, links, focus ring, active tab, selected item border |
| `brand-hover` | `#0a5a51` | `#58e0d3` | Primary button hover |
| `brand-soft` | `#e3f3f0` | `#113a37` | Selected list item, active choice card, toggled view switch |
| `on-brand` | `#ffffff` | `#06201e` | Text on `brand` |
| `accent` | `#4f46e5` | `#a5a0fb` | Rare second emphasis, e.g. AI-suggested content |
| `accent-soft` | `#ebeafe` | `#241f52` | Background for AI-suggested content |

### 1.3 Status (badges, callouts, row highlights)

Every status is shown with a word and a glyph, never colour alone.

| Role | Glyph | Foreground light / dark | Background light / dark | Words |
|---|---|---|---|---|
| neutral | ○ | `#4c5261` / `#c3cad6` | `#eef0f4` / `#262d3a` | Draft, Closed, Paused, No change, Required, Disabled, ERP type |
| progress | ◐ | `#1d5fc4` / `#8fb7ff` | `#e4edfc` / `#16294a` | Submitted, Validated, Sent to ERP, Onboarding |
| success | ✓ | `#157a4a` / `#74d99f` | `#e1f5e9` / `#0f2f20` | Confirmed, Fulfilled, Active, Enabled, Validation passed |
| warning | ▲ | `#8a5a00` / `#f0c164` | `#fdf0d2` / `#352709` | Retrying, To verify, Override, field being edited |
| danger | ✕ | `#c0291c` / `#f09a90` | `#fde3df` / `#38100c` | Rejected, Failed, Cancelled, missing value, errors |

### 1.4 Source colours (request preview and field mapping)

Used to show where a value in a request comes from.

| Source | Colour token | Example |
|---|---|---|
| Instance (base URL, settings, credentials) | `status-progress-fg` (blue) | `?sap-client=100` |
| ERP type (paths, fixed values) | `ink` | `/sap/opu/odata/sap/API_SALES_ORDER_SRV` |
| Order (order fields, dates) | `status-success-fg` (green) | `"PurchaseOrderByCustomer": "CDW-PO-10422"` |
| Field being edited | `status-warning-bg` fill, `status-warning-fg` text and 1px outline | the value that changes as you type |
| Missing or invalid | `status-danger-bg` fill, `status-danger-fg` text | `‹missing: settings.sales_org›` |

### 1.5 Gradients (sparingly)

| Token | Light | Use |
|---|---|---|
| `brand-grad` | `linear-gradient(135deg, #0d6e63 0%, #0ea5a0 55%, #22b8cf 100%)` | Logo mark, small brand accents |
| `hero-grad` | `linear-gradient(135deg, #0b3f3a 0%, #0d6e63 48%, #116f88 100%)` | Home or overview header only |
| `accent-grad` | `linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%)` | AI assistant entry point only |
| `sheen` | `radial-gradient(1200px 400px at 12% -10%, rgba(34,184,207,0.18), transparent 60%)` | Optional page-top glow on overview pages |

Never on buttons, tables, forms or status.

---

## 2. Typography

Fonts: **IBM Plex Sans** for text, **IBM Plex Mono** for data. Self-host them in the product
(no font CDN).

| Style | Font | Size / line height | Weight | Use |
|---|---|---|---|---|
| page-title | Sans | 24 / 32 | 600, letter-spacing -0.01em | Top bar title |
| title | Sans | 18 / 26 | 600 | Page heading |
| heading | Sans | 16 / 24 | 600 | Panel title |
| body | Sans | 14 / 20 | 400 | Default text |
| body-strong | Sans | 14 / 20 | 600 | Labels, list item names |
| caption | Sans | 12 / 16 | 400 | Hints under fields, help text |
| label | Sans | 12 / 16 | 600, uppercase, letter-spacing 0.04em | Table column headers (11px in dense tables) |
| data | Mono | 13 / 18 | 400 | IDs, codes, URLs, paths, JSON, timestamps, field names |

Number columns: right-aligned, tabular numerals.

---

## 3. Spacing, radius, elevation

| Spacing | Value | Typical use |
|---|---|---|
| `space-1` | 4px | Gap inside badges, between label and hint |
| `space-2` | 8px | Between buttons, inside small controls |
| `space-3` | 12px | Table cell padding, between form fields |
| `space-4` | 16px | Panel padding |
| `space-5` | 20px | Rare |
| `space-6` | 24px | Between panels, page padding |
| `space-8` | 32px | Between page sections |

| Radius | Value | Use |
|---|---|---|
| `radius-sm` | 4px | Badges, highlights |
| `radius-md` | 8px | Buttons, inputs, tables, code blocks, collapsible rows |
| `radius-lg` | 12px | Panels, cards, request preview |
| `radius-xl` | 18px | Hero or overview cards only |

| Elevation | Light value | Use |
|---|---|---|
| none (1px `line` border) | — | Panels and cards: separate with borders, not shadows |
| `shadow-card` | `0 1px 2px rgba(16,24,40,.04), 0 2px 8px rgba(16,24,40,.06)` | Draggable cards (e.g. Kanban) |
| `shadow-lift` | `0 2px 4px rgba(16,24,40,.06), 0 12px 28px rgba(16,24,40,.10)` | Card being dragged |
| `shadow-overlay` | `0 12px 32px rgba(16,24,40,.16)` | Menus, dialogs, drawers |

Motion: none by default; 120ms ease fade for menus and dialogs only.

---

## 4. Components

| Component | Spec |
|---|---|
| Button, primary | 32px high, `radius-md`, `brand` fill, `on-brand` text, 600 weight. One per view. |
| Button, secondary | 32px, `surface-raised` fill, 1px `line-strong` border, `ink` text |
| Button, danger | Secondary shape, `status-danger-fg` text and border; hover `status-danger-bg` |
| Button, small | 24px high, 13px text |
| Disabled button | 50% opacity, stays visible, with a one-line reason underneath in `caption` |
| Input / select | 32px, `radius-md`, 1px `line-strong` border, `surface-raised` fill; placeholder examples start with "e.g." |
| Field | Label (body-strong 13px) → hint (caption, `ink-muted`) → input → error (caption, `status-danger-fg`) |
| Panel | `surface-raised`, 1px `line` border, `radius-lg`, 16px padding, 24px gap between panels |
| Table | 32px rows, `line` row dividers, header row `surface-sunken` with `label` style |
| Badge | `radius-sm`, 12px 600, glyph + word, status role colours (1.3) |
| Tabs | 40px, `ink-muted` text, active tab `ink` 600 with 2px `brand` underline; optional one-line hint below the label |
| List item (left column) | Name in body-strong, code in data style below; selected: `brand-soft` fill and `brand` border |
| Choice card (radio) | 1px `line-strong` border, `radius-md`; selected: `brand` border and `brand-soft` fill |
| Collapsible row | 40px summary: ▸ name, badge, method and path in mono, count; expands to a body with a top divider |
| Callout | `radius-md`, 12px padding; info = progress colours, success, danger; text says what happened and what to do |
| Code block | `surface-sunken`, `radius-md`, data font |
| Request preview | Panel with `line-strong` border, sticky beside the form; URL line in `surface-sunken`; source colours (1.4); legend at the bottom |
| Focus ring | 2px solid `brand` outline, 2px offset, on every interactive element |

---

## 5. Layout

| Area | Rule |
|---|---|
| Top bar | `surface-raised`, bottom `line` border, title + one-line subtitle, theme switch on the right |
| Tabs bar | Under the top bar, `surface-raised`, bottom `line` border |
| Page header | Title + one-sentence description on the left, page actions on the right |
| List + detail | Left list 300px, detail fills the rest |
| Editor + preview | Form left, live preview right (about 44% wide, min 360px), sticky; below 1250px wide the preview moves above the form |
| Page padding | 24px |

---

## 6. Accessibility and copy

- Text contrast at least 4.5:1, control borders at least 3:1, in both themes.
- Never use colour alone: every status has a word and a glyph; highlights also have an outline.
- Real `<label>`, `<button>`, `<input>` elements; everything reachable by keyboard.
- Copy: sentence case, plain and active, no emoji or exclamation marks. Errors say what happened
  and what to do. Buttons are verbs: "Add instance", "Save changes", "Run dry run".
- Reseller-facing pages never show ERP names, instance names or ERP record IDs.
- Both light and dark themes must work. Switch with `data-theme="dark"` on the root element.

---

## 7. CSS tokens (copy into a design tool or stylesheet)

```css
:root {
  --surface: #f7f9fc; --surface-raised: #ffffff; --surface-sunken: #eef1f6;
  --line: #e1e4ea; --line-strong: #c3c9d3;
  --ink: #141821; --ink-muted: #5c6270;
  --brand: #0d6e63; --brand-hover: #0a5a51; --brand-soft: #e3f3f0; --on-brand: #ffffff;
  --accent: #4f46e5; --accent-soft: #ebeafe;
  --status-neutral-fg: #4c5261;  --status-neutral-bg: #eef0f4;
  --status-progress-fg: #1d5fc4; --status-progress-bg: #e4edfc;
  --status-success-fg: #157a4a;  --status-success-bg: #e1f5e9;
  --status-warning-fg: #8a5a00;  --status-warning-bg: #fdf0d2;
  --status-danger-fg: #c0291c;   --status-danger-bg: #fde3df;
  --brand-grad: linear-gradient(135deg, #0d6e63 0%, #0ea5a0 55%, #22b8cf 100%);
  --hero-grad: linear-gradient(135deg, #0b3f3a 0%, #0d6e63 48%, #116f88 100%);
  --accent-grad: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
  --shadow-overlay: 0 12px 32px rgba(16, 24, 40, 0.16);
  --shadow-card: 0 1px 2px rgba(16, 24, 40, 0.04), 0 2px 8px rgba(16, 24, 40, 0.06);
  --shadow-lift: 0 2px 4px rgba(16, 24, 40, 0.06), 0 12px 28px rgba(16, 24, 40, 0.10);
  --ring: 0 0 0 2px var(--surface-raised), 0 0 0 4px var(--brand);
  --space-1: 4px; --space-2: 8px; --space-3: 12px; --space-4: 16px;
  --space-5: 20px; --space-6: 24px; --space-8: 32px;
  --radius-sm: 4px; --radius-md: 8px; --radius-lg: 12px; --radius-xl: 18px;
  --transition: 120ms ease;
  --font-sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
}

[data-theme="dark"] {
  --surface: #0d1017; --surface-raised: #1f2530; --surface-sunken: #161b25;
  --line: #262d3a; --line-strong: #39414f;
  --ink: #eef1f6; --ink-muted: #9aa3b2;
  --brand: #2fd4c4; --brand-hover: #58e0d3; --brand-soft: #113a37; --on-brand: #06201e;
  --accent: #a5a0fb; --accent-soft: #241f52;
  --status-neutral-fg: #c3cad6;  --status-neutral-bg: #262d3a;
  --status-progress-fg: #8fb7ff; --status-progress-bg: #16294a;
  --status-success-fg: #74d99f;  --status-success-bg: #0f2f20;
  --status-warning-fg: #f0c164;  --status-warning-bg: #352709;
  --status-danger-fg: #f09a90;   --status-danger-bg: #38100c;
  --brand-grad: linear-gradient(135deg, #0b4a44 0%, #0ea5a0 55%, #22b8cf 100%);
  --hero-grad: linear-gradient(135deg, #0a2f2b 0%, #0d5f58 50%, #0e5064 100%);
  --accent-grad: linear-gradient(135deg, #6d64f0 0%, #9b6bf0 100%);
  --shadow-overlay: 0 12px 32px rgba(0, 0, 0, 0.5);
  --shadow-card: 0 1px 2px rgba(0, 0, 0, 0.3), 0 2px 10px rgba(0, 0, 0, 0.35);
  --shadow-lift: 0 2px 4px rgba(0, 0, 0, 0.3), 0 14px 30px rgba(0, 0, 0, 0.45);
}
```

## 8. Design tokens as JSON (for Figma Tokens Studio or similar)

```json
{
  "light": {
    "surface": "#f7f9fc", "surface-raised": "#ffffff", "surface-sunken": "#eef1f6",
    "line": "#e1e4ea", "line-strong": "#c3c9d3", "ink": "#141821", "ink-muted": "#5c6270",
    "brand": "#0d6e63", "brand-hover": "#0a5a51", "brand-soft": "#e3f3f0", "on-brand": "#ffffff",
    "accent": "#4f46e5", "accent-soft": "#ebeafe",
    "status-neutral-fg": "#4c5261", "status-neutral-bg": "#eef0f4",
    "status-progress-fg": "#1d5fc4", "status-progress-bg": "#e4edfc",
    "status-success-fg": "#157a4a", "status-success-bg": "#e1f5e9",
    "status-warning-fg": "#8a5a00", "status-warning-bg": "#fdf0d2",
    "status-danger-fg": "#c0291c", "status-danger-bg": "#fde3df"
  },
  "dark": {
    "surface": "#0d1017", "surface-raised": "#1f2530", "surface-sunken": "#161b25",
    "line": "#262d3a", "line-strong": "#39414f", "ink": "#eef1f6", "ink-muted": "#9aa3b2",
    "brand": "#2fd4c4", "brand-hover": "#58e0d3", "brand-soft": "#113a37", "on-brand": "#06201e",
    "accent": "#a5a0fb", "accent-soft": "#241f52",
    "status-neutral-fg": "#c3cad6", "status-neutral-bg": "#262d3a",
    "status-progress-fg": "#8fb7ff", "status-progress-bg": "#16294a",
    "status-success-fg": "#74d99f", "status-success-bg": "#0f2f20",
    "status-warning-fg": "#f0c164", "status-warning-bg": "#352709",
    "status-danger-fg": "#f09a90", "status-danger-bg": "#38100c"
  },
  "space": { "1": "4px", "2": "8px", "3": "12px", "4": "16px", "5": "20px", "6": "24px", "8": "32px" },
  "radius": { "sm": "4px", "md": "8px", "lg": "12px", "xl": "18px" },
  "font": {
    "sans": "IBM Plex Sans",
    "mono": "IBM Plex Mono",
    "scale": {
      "page-title": "24/32 600", "title": "18/26 600", "heading": "16/24 600",
      "body": "14/20 400", "body-strong": "14/20 600", "caption": "12/16 400",
      "label": "12/16 600 uppercase", "data": "13/18 mono 400"
    }
  }
}
```
