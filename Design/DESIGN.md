---
name: Technical Precision
colors:
  surface: '#13121b'
  surface-dim: '#13121b'
  surface-bright: '#393842'
  surface-container-lowest: '#0e0d16'
  surface-container-low: '#1b1b24'
  surface-container: '#1f1f28'
  surface-container-high: '#2a2933'
  surface-container-highest: '#35343e'
  on-surface: '#e4e1ee'
  on-surface-variant: '#c7c4d8'
  inverse-surface: '#e4e1ee'
  inverse-on-surface: '#302f39'
  outline: '#918fa1'
  outline-variant: '#464555'
  surface-tint: '#c4c0ff'
  primary: '#c4c0ff'
  on-primary: '#2000a4'
  primary-container: '#8781ff'
  on-primary-container: '#1b0091'
  inverse-primary: '#4f44e2'
  secondary: '#45d8ed'
  on-secondary: '#00363d'
  secondary-container: '#00bacd'
  on-secondary-container: '#00444d'
  tertiary: '#ffb785'
  on-tertiary: '#502500'
  tertiary-container: '#db761f'
  on-tertiary-container: '#461f00'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#e3dfff'
  primary-fixed-dim: '#c4c0ff'
  on-primary-fixed: '#100069'
  on-primary-fixed-variant: '#3622ca'
  secondary-fixed: '#98f0ff'
  secondary-fixed-dim: '#45d8ed'
  on-secondary-fixed: '#001f24'
  on-secondary-fixed-variant: '#004f58'
  tertiary-fixed: '#ffdcc6'
  tertiary-fixed-dim: '#ffb785'
  on-tertiary-fixed: '#301400'
  on-tertiary-fixed-variant: '#713700'
  background: '#13121b'
  on-background: '#e4e1ee'
  surface-variant: '#35343e'
typography:
  header-title:
    fontFamily: Segoe UI
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 20px
  table-header:
    fontFamily: Segoe UI
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.02em
  table-cell:
    fontFamily: Segoe UI
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
  data-mono:
    fontFamily: Consolas
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
  label-sm:
    fontFamily: Segoe UI
    fontSize: 11px
    fontWeight: '400'
    lineHeight: 14px
  status-code:
    fontFamily: Consolas
    fontSize: 10px
    fontWeight: '700'
    lineHeight: 12px
spacing:
  unit: 4px
  table-row-height: 32px
  toolbar-height: 48px
  sidebar-width: 200px
  gutter: 1px
  padding-dense: 8px
  padding-standard: 12px
---

## Brand & Style

This design system is built for a senior engineering aesthetic, emphasizing utility, speed, and information density over decorative flourishes. The personality is hyper-professional, reminiscent of high-performance system utilities where data throughput is the primary focus.

The design style is **Brutalist-Minimalism**: it utilizes a strictly flat architecture with zero corner radii to maximize screen real estate and align with the rigid vertical and horizontal axes of a professional workstation. The interface favors a "dashboard" approach where every pixel serves a functional purpose, ensuring that power users can monitor dozens of concurrent processes without visual fatigue.

## Colors

The palette is anchored in deep "Midnight Blue" tones to reduce eye strain during long-term monitoring. 

- **Backgrounds:** Tiered to create structural separation without using shadows. The primary background houses the main content, while the tertiary is reserved for deep-set utility bars or status strips.
- **Accents:** The primary Purple (#6C63FF) is used exclusively for active states and primary actions. Functional colors (Success, Warning, Error) follow standard engineering patterns to provide immediate diagnostic feedback.
- **Contrast:** High contrast is maintained between text and background to ensure legibility in data-heavy tables.

## Typography

Typography is treated as a functional data point rather than a stylistic element. 

- **General UI:** Uses 'Segoe UI' (represented here by the Inter system font for modern compatibility) for its high legibility and compact character width.
- **Monospace Integration:** 'Consolas' is strictly enforced for numerical data, file sizes, timestamps, and transfer speeds. This ensures that columns of numbers align perfectly (tabular figures), allowing users to scan for changes in magnitude instantly.
- **Alignment:** All text is left-aligned by default, adhering to the logic of standard file explorers and debuggers.

## Layout & Spacing

The layout utilizes a **Fixed Utility Grid**. Unlike consumer web apps, whitespace is minimized to increase the "Signal-to-Noise" ratio.

- **Grid:** A 4px baseline grid governs all spacing. 
- **The Sidebar:** Fixed-width container for category navigation (All, Downloading, Finished, Queues).
- **The Main View:** A dense data grid (Table) that stretches to fill the remaining viewport.
- **Dividers:** 1px borders are used in place of margins to separate functional zones, reinforcing the "Flat" architectural style.

## Elevation & Depth

This system avoids shadows and Z-axis depth entirely to maintain its senior engineering aesthetic. Depth is communicated through **Tonal Layering** and **Structural Outlines**:

- **Active State:** Communicated by changing the background color to the Hover surface (#1A1A2E) or by adding a 2px solid Purple accent on the left edge of an item.
- **Layering:** The primary UI surface sits at the bottom, with modal dialogs or dropdowns distinguished only by a Default Border (#2A2A3E) and a slightly darker Tertiary background.
- **Input Focus:** Indicated by a high-contrast 1px solid border in the primary accent color.

## Shapes

The shape language is strictly **Rectilinear**. 

- **Corner Radius:** All elements (buttons, windows, input fields, cards, and selection highlights) must have a 0px border-radius.
- **Visual Logic:** Sharp corners reinforce the precision of the software and ensure that the interface feels like an integrated part of the OS environment.
- **Consistency:** No exceptions are made for "pill-shaped" tags or rounded checkboxes; every container is a perfect rectangle.

## Components

### Buttons
- **Toolbar Buttons:** Large icons (24px) with label text centered underneath. No background in idle state; Hover surface (#1A1A2E) on mouseover.
- **Action Buttons:** Filled rectangles using the Primary Accent. Text is always uppercase or title case for high visibility.

### Data Tables (Core Component)
- **Header:** Sticky top, Subtle Border (#1E1E2E) bottom, Secondary Text color.
- **Rows:** Alternating subtle background tints (Zebra striping) for readability. Height is fixed at 32px.
- **Progress Bars:** Flat 4px-high bars inside table cells. Background is Tertiary, fill is Success (Green) or Primary (Purple).

### Inputs & Fields
- **Search/Path:** 1px Default Border. Monospace font for file paths. No internal padding greater than 8px.

### List Items (Sidebar)
- **Hover:** Full-width background color change to Hover Surface.
- **Selected:** Background color change + Primary Accent left-border (3px).

### Status Badges
- Small rectangular blocks with no rounding. Background color corresponds to the status (e.g., #EF5350 for "Error") with Primary Text.