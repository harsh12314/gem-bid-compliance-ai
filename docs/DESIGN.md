# Design System

Visual direction: a **government-portal look** modelled on the MyGov India home page
(tricolour-inspired gradient top bar, clean white header with a search field, warm
terracotta accent, royal-blue statistics, generous white space). Values below were sampled
from a screenshot of that page, then adjusted where needed for accessibility.

> **Restrictions (important).**
> - Do **not** use the State Emblem of India. Its use is restricted by law (State Emblem of India (Prohibition of Improper Use) Act, 2005).
> - Do **not** use the MyGov or GeM logos, or any official government branding.
> - Show a permanent banner: **"Academic prototype. Mock data. Not an official government system."**
> - Use a neutral app mark (a simple shield or document-check icon) in the header.

## 1. Principles
1. **Evidence first.** Every result sits next to its reason and its source document.
2. **Calm, official, readable.** Plain English, no jargon, no decoration that does not help.
3. **Uncertainty is visible.** "Needs review" is a normal, neutral state, not an error.
4. **Accessible by default.** WCAG 2.1 AA, keyboard-first, skip link. We do not claim GIGW compliance.

## 2. Tokens
File: `frontend/src/styles/tokens.css`
```css
:root {
  /* Brand and accents (sampled from the reference page) */
  --color-bar-1: #2AB898;   /* top gradient stops, left to right */
  --color-bar-2: #2997C4;
  --color-bar-3: #647EBE;
  --color-bar-4: #B35DA0;
  --color-bar-5: #D1606F;
  --color-bar-6: #EB6F28;
  --color-accent: #D97F59;        /* decorative accent, focus ring, large UI only */
  --color-action: #B5532D;        /* primary button background (white text, ~4.9:1) */
  --color-action-hover: #9A4624;
  --color-icon-orange: #E96C2E;   /* floating action icons */
  --color-stat-blue: #456EDE;     /* big numbers on white (~4.6:1) */
  --color-link: #2966A3;          /* links, back-to-top (~6:1 on white) */

  /* Neutrals */
  --color-text: #212121;
  --color-text-muted: #757575;    /* placeholders, captions: use only at 14px+ bold or 18px+ */
  --color-border: #D8D8D8;
  --color-bg: #FFFFFF;
  --color-bg-subtle: #F7F7F7;
  --color-bg-tint: #FFF4EE;       /* warm highlight */

  /* Status (text on tinted chip backgrounds, verify contrast when changing) */
  --status-pass-fg: #1B7F4B;   --status-pass-bg: #E6F4EC;
  --status-fail-fg: #B3261E;   --status-fail-bg: #FDECEA;
  --status-review-fg: #8A5A00; --status-review-bg: #FFF4D6;
  --status-skip-fg: #5F5F5F;   --status-skip-bg: #EFEFEF;

  /* Type */
  --font-sans: "Noto Sans", "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
  --fs-xs: 12px; --fs-sm: 14px; --fs-md: 16px; --fs-lg: 20px; --fs-xl: 28px; --fs-stat: 36px;

  /* Shape and space (4px base) */
  --radius-sm: 6px; --radius-md: 10px; --radius-pill: 999px;
  --space-1: 4px; --space-2: 8px; --space-3: 12px; --space-4: 16px;
  --space-5: 24px; --space-6: 32px; --space-7: 48px;
  --shadow-card: 0 2px 10px rgba(0,0,0,0.10);
  --focus-ring: 3px solid var(--color-accent);
}
```
Top bar gradient: `linear-gradient(90deg, var(--color-bar-1), var(--color-bar-2), var(--color-bar-3), var(--color-bar-4), var(--color-bar-5), var(--color-bar-6))`.

## 3. Typography
- **Noto Sans** (free, supports Devanagari for a future Hindi interface). Load via `@fontsource/noto-sans` so it works offline.
- Page title 28px/600, section title 20px/600, body 16px/400, table text 14px, captions 12px.
- Statistic numbers 36px/600 in `--color-stat-blue`, suffix and labels 14px.
- Labels in stat strips and table headers: UPPERCASE, `letter-spacing: 0.04em`, 13px.

## 4. Layout
- **Top bar** (56px): full-width gradient. Left: the text **"ACADEMIC PROTOTYPE"** in white uppercase (do not use the flag icon or the words "Government of India", which the reference page uses for the real portal). Right: "Skip to main content" link, language selector (English only for now, outlined pill), accessibility icon, user menu.
- **Header** (about 96px, white, bottom border): app mark and name at left, search field with category dropdown and a pill **Search** button in the centre, menu (hamburger) and user avatar circle at right.
- **Content:** max width 1280px, centred, 24px side padding. 12-column grid, 24px gutters.
- **Stats strip:** a white card with `--shadow-card` and 10px radius, overlapping the header area by 24px, six or four equal columns with 1px dividers.
- **Floating actions:** vertical stack of white pill buttons with orange line icons, fixed on the right edge. Use only **Help** and **Glossary**.
- **Back-to-top:** 40px rounded square, `--color-link` background, white arrow, bottom right, shown after scrolling 400px.

## 5. Components
| Component | Spec |
|---|---|
| Primary button | Pill, `--color-action` background, white text 16px/600, height 44px, hover `--color-action-hover` |
| Secondary button | Pill, white background, 1px `--color-action` border and text |
| Search field | 44px tall, 1px `--color-border`, radius 10px, placeholder `--color-text-muted`, category select attached on the right |
| Stat card item | Big number (`--fs-stat`, blue) + small suffix + uppercase label |
| Card | White, radius 10px, `--shadow-card`, 24px padding |
| Table | 14px, sticky header, zebra rows `--color-bg-subtle`, row hover `--color-bg-tint` |
| Status chip | Pill, 12px/600 uppercase, colours from status tokens, always with an icon and a text label (never colour alone) |
| Upload dropzone | Dashed 2px `--color-accent` border, tinted background, accepts PDF/PNG/JPG, shows file list with status |
| Confidence bar | Thin bar under each extracted field. Below threshold shows a "Low confidence" chip |
| Evidence viewer | Document image on the left with highlighted field boxes, field list on the right, each field clickable |
| Review card | Check name, reason, evidence thumbnail, Approve and Reject buttons, comment box |
| Toast | Top right, 4 s, `role="status"` |
| Empty state | Simple line icon, one sentence, one action |

## 6. Screens
1. **Login.**
2. **Dashboard:** stats strip (Bids, Compliant, Non-compliant, Needs review), recent bids table.
3. **Tender detail:** required documents, rule list with versions, clauses.
4. **Bid detail:** documents with type and status, **Run verification** button, checks table with status chips and reasons, verdict banner.
5. **Document viewer:** the evidence viewer with extracted fields and confidence.
6. **Review queue and review card.**
7. **Audit trail** for a bid.
8. **Report preview and download.**

Wireframe of the bid detail screen:
```
[ gradient top bar: ACADEMIC PROTOTYPE ................ skip | EN | a11y | user ]
[ mark  Bid Compliance   [ search ........ | All v ] (Search)        =  (o) ]
 +------------- stats strip --------------------------------------------+
 |  12 BIDS  |  7 COMPLIANT  |  2 NON-COMPLIANT  |  3 NEEDS REVIEW       |
 +-----------------------------------------------------------------------+
 Bid: Sample Traders Pvt Ltd        Verdict: [ PENDING REVIEW ]  (Run verification)
 Documents:  PAN card [EXTRACTED]   GST certificate [EXTRACTED]   Udyam [FAILED]
 Checks:
 | RULE            | RESULT        | REASON                         | EVIDENCE |
 | PAN format      | [PASS]        | Matches AAAAA9999A             | view     |
 | PAN in GSTIN    | [NEEDS REVIEW]| Low OCR confidence on gstin    | view     |
 | GST lookup      | [PASS]  (simulated registry)                    | view     |
```

## 7. Wording
- Say **"Needs review"**, never "Failed", for uncertainty.
- Reasons are one plain sentence: "PAN inside GSTIN does not match the PAN card."
- Always label mock lookups: "Simulated registry response."
- Buttons are verbs: Upload documents, Run verification, Approve, Reject, Download report.

## 8. Accessibility
- Contrast: text 4.5:1, large text and UI parts 3:1. `--color-accent` is not used for small text.
- Visible focus ring (`--focus-ring`) on every interactive element.
- Skip-to-content link is the first focusable element.
- Never rely on colour alone. Chips carry icon and text.
- Tables use real `<th scope>`. Images and the evidence viewer have text alternatives.
- Forms: labels linked to inputs, errors announced with `aria-live`.
- Respect `prefers-reduced-motion`.

## 9. Responsive
Breakpoints 640, 1024, 1280px. Stats strip becomes 2x2 below 1024px. Tables scroll horizontally inside their own container below 640px. Floating actions move into the menu below 640px.

## 10. Implementation notes
- React + Vite + TypeScript. Styling with CSS variables above plus CSS Modules or plain CSS. No heavy component library.
- Shared kit lives in `frontend/src/components/ui/`. Features import from it and do not restyle components themselves.
- Dark mode is supported via `:root[data-theme="dark"]` token overrides in `frontend/src/styles/tokens.css`, toggled from the top bar (`ThemeToggle`) and persisted in `localStorage` (`bidcheck-theme`).
- Check every new colour pair with a contrast checker before use.
