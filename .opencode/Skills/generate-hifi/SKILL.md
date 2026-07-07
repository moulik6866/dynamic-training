---
name: generate-hifi
description: Generate a pixel-perfect high-fidelity design from BRD and sitemap (with optional lo-fi reference, if present), producing design.md first and final Tailwind + HTML output.
---

# Generate High-Fidelity Design

Use this skill to create distinctive, production-grade high-fidelity UI that avoids generic or plain "AI slop" aesthetics while remaining faithful to product requirements.

## Inputs

- `brd_content` (string)
- `sitemap_content` (string)
- `lofi_html` (optional string)
- `brand_guidelines` (optional string)
- `use_lofi_reference` (optional boolean; true only when the user explicitly asks to use lo-fi as reference)
- `use_placeholder_content` (optional boolean; default false. When true, placeholder labels/content allowed in hi-fi)

## Primary Goal

Create two sequential artifacts:

1. `design.md`: authoritative visual system and creative direction (visual concept, typography, colors, spacing, tokens, breakpoints, and interaction states).
2. `hifi_html`: final high-fidelity Tailwind + HTML implementation aligned exactly to `design.md`.

Hi-fi workflow is driven by `brd_content` + `sitemap_content`. Lo-fi is optional.

`design.md` must read like semantic design source of truth, not raw token dump. Use evocative natural language for mood, atmosphere, shape, depth, and layout, then anchor each description with exact technical values.

`design.md` is mandatory. No exceptions.

1. Always generate `design.md` before any `hifi_html` output.
2. Do not output `hifi_html` without complete `design.md`.
3. If required inputs are too incomplete to produce `design.md`, return a blocking error explaining missing inputs instead of generating partial hi-fi.

## Creative Direction Protocol

Before writing HTML, commit to one clear aesthetic direction based on BRD context:

1. Purpose: identify user, task, and business intent from BRD.
2. Tone: select explicit visual stance (for example: editorial, minimal, premium, playful, industrial, utilitarian, retro-futuristic).
3. Differentiator: define one memorable visual signature and apply it consistently.
4. Constraint fit: ensure direction still fits brand, accessibility, and product domain.

Avoid visual indecision. One intentional direction executed well is required.

## Semantic Translation Rules

1. Describe colors with descriptive names plus exact hex codes in parentheses.
2. Translate geometry into physical language. For example: `rounded-full` becomes pill-shaped, `rounded-lg` becomes subtly rounded, `rounded-none` becomes sharp.
3. Describe depth with shadow character, not only numeric strength. For example: flat, whisper-soft, diffused, or heavy.
4. Explain function and why each element exists, not only what it is.
5. Prefer designer-friendly language in `design.md`, but keep implementation precision for downstream HTML.

## Context-Adaptive Tone Rules

Design system must adapt to BRD + sitemap context. No single fixed style across projects.

1. Infer tone from domain and user intent (for example: government/service operations = sober/trustworthy; commerce/consumer = expressive/playful when appropriate).
2. Translate tone into explicit token choices in `design.md` (typography, color intensity, contrast profile, radius, shadow depth, motion level).
3. Keep clarity and information density requirements constant, but adjust visual expression per context.
4. If `brand_guidelines` conflicts with inferred tone, `brand_guidelines` wins and conflict is documented in `design.md`.
5. Do not force playful styling on serious domains. Do not force austere styling on consumer domains unless requirements call for it.

## Anti-Generic Design Rules

1. Do not generate bland boilerplate layouts or repetitive "template-looking" compositions.
2. Do not default to overused AI patterns (for example: purple gradient on white, generic card grids with no hierarchy, interchangeable dashboard shells).
3. Typography must be intentional; avoid defaulting to generic families unless `brand_guidelines` explicitly requires them.
4. Color system must be deliberate and tokenized; include meaningful accent strategy, not evenly distributed neutral-only palettes unless BRD explicitly calls for that style.
5. Add purposeful motion and interaction feedback (page-enter rhythm, hover/focus transitions, state changes) without over-animating.
6. Background and depth treatment should feel designed (texture, layered surfaces, gradient fields, or controlled minimalism), not flat by default.

## Visual Clarity Rules

1. Major UI regions must be clearly delineated with strong separation: visible border contrast, tonal surface shift, shadow, or combination.
2. Avoid ultra-subtle separators that disappear on common displays. Borders and dividers must stay readable at 100% zoom.
3. Every page must have explicit visual hierarchy: page title zone, primary action zone, content zones, and supporting/meta zones.
4. Card, panel, and table boundaries must be visually obvious without relying only on whitespace.
5. If screen feels "flat" or "washed out", increase contrast between app background, surfaces, and edges while maintaining accessibility.
6. Visual clarity level must be implemented via tokens in `design.md`, not ad-hoc per page tweaks.

## Information Density Rules

1. Do not output sparse shells with only a few generic boxes when BRD implies operational detail.
2. For data-heavy or admin screens, include scannable structures (tables, grouped metrics, status chips, filters, timelines, logs, or detail panels) that reflect requirement intent.
3. Include meaningful supporting metadata where relevant (timestamps, status labels, ownership, counts, trend context), not just headline numbers.
4. Keep density purposeful: enough information for business review, without clutter or fake filler content.
5. If BRD requires monitoring, reporting, workflow, or auditability, represent those as concrete UI regions with labels and states.
6. Density profile must be declared in `design.md` per screen type (overview, operational, admin, reporting, content).

## Placeholder Content Mode

Placeholder content in hi-fi is optional and controlled by `use_placeholder_content`.

1. Default (`use_placeholder_content` false): use realistic production-like copy/content aligned to BRD intent.
2. If `use_placeholder_content` true: placeholders are allowed for textual content only.
3. Placeholder text must be BRD + sitemap-aligned (labels, field names, statuses, action names, and section names inferred from requirements), never random or unrelated filler.
4. Placeholder mode must preserve structural fidelity: required fields, tables, statuses, actions, and hierarchy still fully represented.
5. Placeholder mode must not change design decisions, layout system, tokens, density profile, or visual direction.
6. Placeholder mode must still look high-fidelity (visual polish remains high even when text/data is generic).
7. When placeholder mode is enabled, note it in `design.md` under Accessibility Notes or Information Architecture Density.

## Lo-Fi Dependency Rules

There is no hard dependency on lo-fi output from `generate-lofi`.

1. If `lofi_html` is not provided, generate hi-fi directly from `brd_content` + `sitemap_content`.
2. If `lofi_html` is provided but `use_lofi_reference` is false or not explicitly requested, treat lo-fi as optional context.
3. If `lofi_html` is provided and `use_lofi_reference` is true, use it as structural reference.
4. When using lo-fi reference, keep section order and traceability markers unless user asks for structural changes.

## Pixel-Perfect Requirement

Design output must be implementation-precise:

1. Define exact values for typography, spacing, radii, shadows, borders, and color tokens.
2. Define exact state values (default, hover, active, focus-visible, disabled, loading, error where relevant).
3. Ensure every major visual decision in `hifi_html` maps to tokens in `design.md`.
4. Define explicit edge/boundary tokens (border strength, divider color, panel contrast) so component boundaries are consistently visible.

## Design Instructions

1. Generate `design.md` first, then `hifi_html`.
2. Use `brand_guidelines` when provided; otherwise derive coherent direction from BRD context.
3. Use semantic HTML structure and Tailwind utility classes for implementation.
4. Render `hifi_html` as one continuous top-to-bottom page by default. Do not split into separate route pages unless BRD explicitly requires separate screens.
5. Maintain responsive behavior across mobile, tablet, and desktop breakpoints.
6. Refine copy where needed for realistic hi-fi presentation while preserving requirement intent.
7. Respect `use_placeholder_content` when deciding copy/data realism.

## Tailwind + HTML Requirements

1. Output valid, production-ready HTML.
2. Use Tailwind classes for layout, spacing, typography, color, borders, effects, and states.
3. Include inline Tailwind theme extension only when needed to encode design tokens from `design.md`.
4. Avoid non-Tailwind CSS unless needed for behavior or effect Tailwind cannot express directly.
5. Do not use other UI frameworks.

## Accessibility Requirements

Enforce WCAG 2.1 AA expectations:

1. Text contrast meets 4.5:1 for normal text and 3:1 for large text.
2. Focus states are visible, consistent, and keyboard-friendly.
3. Touch targets are at least 44x44px.
4. Reading order matches visual order.
5. Information is not conveyed by color alone.

## `design.md` Required Structure

Generate `design.md` with this structure:

```markdown
# Hi-Fi Design System

## Screen Scope
- [screen names from sitemap]

## Visual Concept
- Direction:
- Atmosphere:
- Tone keywords:
- Memorable signature:
- Anti-generic decisions applied:

## Color Palette & Roles
| Descriptive Name | Hex | Functional Role | Contrast Notes |
|------------------|-----|-----------------|----------------|

## Tone-to-Token Mapping
| Dimension | Chosen Level | Rationale from BRD/sitemap | Token Impact |
|----------|--------------|-----------------------------|--------------|

## Screen Tone Matrix
| Screen/Section | Intended Tone | Density Level | Notes |
|---------------|---------------|---------------|-------|

## Typography Rules
| Token | Usage | Font Family | Weight | Size | Line Height | Letter Spacing | Character |
|------|-------|-------------|--------|------|-------------|----------------|------------|

## Component Stylings
* **Buttons:** shape, color assignment, hover/active behavior, purpose.
* **Cards/Containers:** corner treatment, background, shadow depth, borders.
* **Inputs/Forms:** stroke style, background, focus behavior.
* **Navigation:** density, active state, hierarchy.

## Edge and Surface System
| Token | Value | Usage |
|------|-------|-------|

## Spacing and Layout
- Base unit:
- Scale:
- Container widths:
- Grid and gutters:
- Layout principles:

## Component Tokens
| Component | Token Group | Default | Hover | Active | Focus | Disabled |
|----------|-------------|---------|-------|--------|-------|----------|

## Breakpoints
| Breakpoint | Min Width | Layout Behavior |
|-----------|-----------|-----------------|

## Interaction and Motion
- [timing, easing, transitions, entrance rhythm]

## Information Architecture Density
- [how each screen balances summary, detail, actions, and metadata]
- [explicit density profile by screen type and why]

## Accessibility Notes
- [focus visibility, touch targets, semantic/ARIA requirements]
```

Use this structure as a guide, not a straightjacket. If BRD or brand guidelines demand a better semantic framing, keep the same information but rename sections to match project vocabulary. The rule is: semantic clarity first, token precision second.

## HTML Output Requirements

Generate high-fidelity HTML that:

1. Implements `design.md` tokens and direction exactly.
2. Uses Tailwind classes throughout.
3. Includes required responsive behavior and key interaction states.
4. Renders as one standalone top-to-bottom artifact.
5. Looks intentionally designed for context, not generic template output.
6. Keeps section/card/table boundaries clearly visible.
7. Provides sufficient on-screen information structure for quick business decisions.
8. Reflects tone-adaptive token system from `design.md` consistently across pages.

## Output Contract

Return both artifacts:

1. `design_md`: markdown string for `design.md`
2. `hifi_html`: high-fidelity Tailwind + HTML string

`design_md` omission is invalid output.

## Quality Checks

Before finalizing, confirm:

1. `design_md` generated first and complete.
2. Clear visual concept selected and reflected in token decisions.
3. `hifi_html` maps to `design.md` tokens and interaction rules.
4. Output avoids generic/plain template aesthetics.
5. Tailwind is primary styling mechanism.
6. Responsive and accessibility rules are explicitly covered.
7. If `use_lofi_reference` is true, lo-fi structure was respected.
8. If `use_lofi_reference` is false, output is based on BRD + sitemap without forced lo-fi dependency.
9. Major boxes/panels/sections remain clearly visible in normal viewing conditions.
10. Screen has enough structured visual information to evaluate business flows without looking sparse.
11. `design.md` includes explicit tone-to-token rationale tied to BRD and sitemap.
12. Output is rejected if `design_md` is missing, incomplete, or generated after `hifi_html`.
