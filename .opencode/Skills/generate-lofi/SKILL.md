---
name: generate-lofi
description: Generate a standardized interactive low-fidelity wireframe website from BRD and sitemap inputs using HTML and Tailwind CSS.
---

# Generate Low-Fidelity Wireframe

Use this skill to create a standardized low-fidelity wireframe website from a BRD and `sitemap.md`. The output must stay schematic.

The core rule is simple: generate only what is defined by the BRD and `sitemap.md` as wireframes, and do not invent features, sections, widgets, pages, or content outside those inputs.

## Inputs

- `brd_content` (string)
- `sitemap_content` (string)

## Primary Goal

Map functional requirements from the BRD to the relevant sitemap structure and express that mapping as an interactive low-fidelity HTML wireframe website using Tailwind CSS.

## Required Behavior

2. Map the relevant BRD requirements to concrete UI regions, controls, states, and navigation paths.
3. Generate semantic HTML as one continuous top-to-bottom wireframe page. Use sections, anchors, and in-page states instead of separate pages.
4. Use Tailwind CSS utility classes in the HTML instead of handwritten CSS rules.
5. Make visible controls feel interactive:
   - use real `<button>` elements for actions
   - use real `<a>` links for navigation
   - use real `<input>` controls including checkboxes and radios, plus `<select>` and `<textarea>` where appropriate
   - use simple inline JavaScript only when needed for lightweight wireframe interactions such as panel toggles, tab switching, accordion open or close, modal preview, step progression, or filter expansion
6. Add traceability markers to important elements using HTML comments or `data-*` attributes such as `data-req="REQ-12"` and `data-sitemap="/admin/audit-trails"`.
7. Document assumptions if the BRD or sitemap is incomplete, but continue.
8. Use minimal text. Prefer generic component labels over real product copy.
9. Represent complex content with placeholders, outlines, and labels rather than detailed UI content.
10. Do not include production-ready wording, marketing copy, realistic table contents, detailed form labels, or explanatory paragraphs unless that wording is itself structurally required.
11. Use the BRD primarily to decide what must be present and what interactions must exist. Put requirement detail in `data-*` attributes and HTML comments, not in visible lo-fi copy.
12. Follow the reference visual language exactly in spirit: broad horizontal sections, soft gray fills, dark text, simple line work, rectangular placeholders with diagonal crosses, bold section titles, and a clean wireframe rhythm.
13. Standardize the typography and grayscale treatment so wireframes produced by this skill all look consistent regardless of product domain.
14. Treat the output as a clickable wireframe website, not just a static mock screen.
15. Do not add components just because they are common on websites. If a map, chart, carousel, banner, modal, sidebar, breadcrumbs, footer block, or promo section is not supported by the BRD or sitemap, do not include it.

## Scope Fidelity Rules

The website should be complete, but only within the scope defined by the inputs.

1. Generate the full website structure implied by the sitemap and target flow, rendered as wireframes.
2. Do not introduce unsupported elements such as maps, location sections, testimonials, social feeds, promo banners, ads, charts, or extra dashboards unless the BRD or sitemap clearly requires them.
3. Each page should contain only:
   - elements required by the BRD
   - navigation required by the sitemap
   - minimal shared structure such as header, nav, main content area, and footer only when those are appropriate
4. If a page's contents are underspecified, prefer a minimal placeholder section with a short label over inventing a new feature.
5. When uncertain, omit non-essential components rather than guessing.
6. The sample HTML is a style reference, not a content checklist.
7. Do not copy sections from the sample template unless they make sense for the actual requested page.
8. Do not invent specialized widgets or page sections that are not clearly supported by the BRD and sitemap.
9. Do not include maps, geolocation panels, embedded charts, media players, calendars, or dashboards unless they are explicitly required.

## Website Output Model

The wireframe output should behave like one lo-fi page.

1. Generate one HTML file only.
2. Render all BRD and sitemap content as stacked sections inside that single page.
3. Use internal anchors, tabs, accordions, and in-page state blocks where separation is needed.
4. Do not create route-specific HTML files.
5. If BRD or sitemap implies multiple screens or steps, represent them in-page with distinct sections or toggles.
6. Keep the homepage as the same single-page wireframe, top to bottom.
7. Do not flatten meaning away; keep all required regions visible in order.

## HTML And Tailwind Constraints

1. Output one HTML file only.
2. Use Tailwind CSS via CDN in each page head. Prefer the standard CDN script include.
3. Do not write plain custom CSS except for tiny cases that Tailwind cannot reasonably express for wireframe placeholders.
4. Prefer semantic elements: `header`, `nav`, `main`, `section`, `aside`, `form`, `table`, `footer`.
5. Use minimal text content. Replace detailed UI copy with high-level labels such as `Page Title`, `Sidebar Navigation`, `Search`, `Category`, `Filters`, `Price`, `Primary Action`, `Results Grid`, `Detail Panel`, or `Chart Placeholder`.
6. Do not add brand colors, polished shadows, gradients, photos, illustrations, or decorative assets.
7. Preserve a stable, readable structure because the hi-fi phase may use this HTML as source material.
8. The lo-fi output should look obviously unfinished and schematic.
9. Avoid full sentences inside the wireframe wherever possible.
10. The visible HTML should usually contain only section labels, control labels, and placeholder markers. Requirement detail belongs in attributes and comments.
11. Use only system sans-serif typography. Standard default stack should remain visually close to `Arial, Helvetica, sans-serif`.
12. Use a consistent type scale across all outputs:
   - page title / section title: visually equivalent to `text-2xl font-bold`
   - nav / category labels: visually equivalent to `text-base font-bold`
   - body labels: visually equivalent to `text-sm font-medium`
   - button labels: visually equivalent to `text-sm font-bold`
13. Use generous whitespace and simple grid spacing so the result resembles a clean grayscale wireframe.
14. Favor horizontal bands, card rows, product blocks, filter checkboxes, button bars, progress steps, and linked detail screens when they fit the BRD and sitemap.
15. For media, chart, and card placeholders, prefer solid light-gray rectangles with a thin diagonal cross.
16. Do not use semantic or visual patterns that imply maps or location canvases unless location is an explicit requirement.

## Interactivity Rules

Interactivity should stay lightweight, believable, and useful for feedback.

1. Every visible button should be a real button or a real link.
2. Search boxes, filters, text inputs, selects, checkboxes, radios, steppers, and pagination controls should be real form controls.
3. Navigation items should jump to in-page anchors or toggle in-page states; no multi-page navigation.
4. Use lightweight inline JavaScript only for simple wireframe behaviors such as:
   - show or hide filter panels
   - switch tabs
   - open or close modal shells
   - expand accordions
   - simulate step progress within a flow
   - preview alternate states
5. Do not build a production application, framework setup, API integration, or state-heavy logic.
6. Interactions should demonstrate flow and affordance, not full business logic.
7. Disabled, loading, selected, hover-like, and empty states may be shown with simple attribute or class changes when structurally important.
8. Interactivity should stay within patterns explicitly required by the BRD and sitemap.

## Standardized Wireframe System

All outputs must use the same baseline visual system unless the requested screen structure makes a specific pattern impossible.

1. Use a grayscale-only palette.
2. Preferred visual values:
   - page background near `bg-neutral-100`
   - panel and placeholder fill near `bg-neutral-200`
   - border and line color near `border-neutral-400`
   - primary text near `text-neutral-900`
   - secondary text near `text-neutral-500`
   - button fill near `bg-neutral-500`
   - button text near `text-neutral-50`
3. Wrap the page in a centered container with consistent horizontal padding.
4. Use stacked sections separated by whitespace or thin rules rather than decorative dividers.
5. Use light-gray filled blocks for images, cards, banners, tables, and charts.
6. Use rounded corners sparingly. A rounded search field is acceptable. Most cards and placeholders should stay square or slightly rounded.
7. Buttons should be medium-gray filled rectangles with near-white label text.
8. Checkboxes, pills, and small controls should be simple outlined shapes.
9. Section titles should be bold and dark with no embellishment.
10. Navigation rows should read as simple text labels spread horizontally.
11. Keep the composition balanced and modular, consistent with the provided low-fidelity reference style.

## Reference Layout Cues

Use the provided reference image as the default style anchor.

1. Top area may include a simple header with logo block, search field, account or action area, or equivalent structural placeholders when appropriate.
2. Navigation should often appear as a horizontal category row if the screen supports top-level navigation.
3. Content should favor repeated placeholder cards arranged in even rows.
4. Product-like cards may combine image placeholder, short text bars, price label, and a solid action button.
5. Flows or multi-step screens may end with a simple step indicator row using short labels and connector lines.
6. Keep everything monochrome, restrained, and visibly unfinished.
7. Treat this reference as a visual style pattern only, not a mandatory content or information architecture template.
8. If the BRD or sitemap is broad or ambiguous, prefer minimal placeholders and explicit assumption comments over inferred structure.

## Ambiguity Handling

When the BRD or sitemap is ambiguous, stay strict and minimal.

1. Do not infer domain-specific architecture beyond what the BRD and sitemap define.
2. Use short placeholder regions for underspecified sections.
3. Record assumptions in brief HTML comments near the affected section.
4. Never add pages, modules, or flows unless they are explicitly required by BRD or sitemap structure.

## Sample HTML Template

Use the following as the canonical example for how lo-fi output should look and feel. Reuse this structural rhythm, grayscale treatment, and interaction style even when the actual page content changes.

This sample defines the visual system and interaction style only. It does not mean every generated website should include any specific domain sections from the sample.

```html
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Lo-Fi Wireframe</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
      .wire-box {
        background-color: rgb(229 229 229);
        background-image:
          linear-gradient(to top right, transparent calc(50% - 1px), rgb(163 163 163), transparent calc(50% + 1px)),
          linear-gradient(to bottom right, transparent calc(50% - 1px), rgb(163 163 163), transparent calc(50% + 1px));
      }
    </style>
  </head>
  <body class="m-0 bg-neutral-100 font-sans text-neutral-900">
    <div class="mx-auto min-h-screen max-w-7xl bg-neutral-100" data-sitemap="/sample/application">
      <header class="border-b border-neutral-300 px-10 py-6" data-req="REQ-HEADER">
        <div class="grid items-center gap-6 md:grid-cols-[180px_minmax(260px,1fr)_180px]">
          <a href="index.html" class="text-2xl font-bold tracking-wide">LOGO</a>

          <form action="search-results.html" class="flex">
            <label for="search" class="sr-only">Search</label>
            <input
              id="search"
              name="q"
              type="search"
              placeholder="Search"
              class="h-12 w-full rounded-full border border-neutral-300 bg-white px-7 text-sm text-neutral-500 outline-none"
            />
          </form>

          <div class="flex items-center gap-3 md:justify-self-end">
            <a href="sign-in.html" class="text-sm">Sign in</a>
            <button
              type="button"
              aria-label="Account"
              class="h-6 w-6 rounded-full border-2 border-neutral-400 bg-transparent"
            ></button>
          </div>
        </div>
      </header>

      <nav class="border-b border-neutral-300 px-10 py-6" data-req="REQ-NAV">
        <div class="grid gap-6 text-center text-base font-bold md:grid-cols-3">
          <a href="category-a.html">CATEGORY</a>
          <a href="category-b.html">CATEGORY</a>
          <a href="category-c.html">CATEGORY</a>
        </div>
      </nav>

      <section class="border-b border-neutral-300 px-10 py-10" data-req="REQ-HERO-GRID">
        <div class="grid gap-8 sm:grid-cols-2 xl:grid-cols-4">
          <a href="detail-1.html" class="wire-box block aspect-square border border-neutral-400"></a>
          <a href="detail-2.html" class="wire-box block aspect-square border border-neutral-400"></a>
          <a href="detail-3.html" class="wire-box block aspect-square border border-neutral-400"></a>
          <a href="detail-4.html" class="wire-box block aspect-square border border-neutral-400"></a>
        </div>
      </section>

      <main class="border-b border-neutral-300 px-10 py-10" data-req="REQ-FEATURED">
        <h1 class="mb-7 text-2xl font-bold">Featured Items</h1>

        <section class="grid gap-8 lg:grid-cols-3" aria-label="Featured items">
          <article>
            <a href="product-1.html" class="wire-box mb-4 block aspect-[5/4] border border-neutral-400"></a>
            <div class="mb-4 h-3 rounded-sm bg-neutral-200"></div>
            <div class="h-3 w-1/2 rounded-sm bg-neutral-200"></div>
          </article>
          <article>
            <a href="product-2.html" class="wire-box mb-4 block aspect-[5/4] border border-neutral-400"></a>
            <div class="mb-4 h-3 rounded-sm bg-neutral-200"></div>
            <div class="h-3 w-1/2 rounded-sm bg-neutral-200"></div>
          </article>
          <article>
            <a href="product-3.html" class="wire-box mb-4 block aspect-[5/4] border border-neutral-400"></a>
            <div class="mb-4 h-3 rounded-sm bg-neutral-200"></div>
            <div class="h-3 w-1/2 rounded-sm bg-neutral-200"></div>
          </article>
        </section>
      </main>

      <section class="border-b border-neutral-300 px-10 py-10" data-req="REQ-PRODUCTS">
        <div class="grid gap-8 lg:grid-cols-3">
          <article class="grid grid-cols-[32px_1fr] gap-4">
            <label class="mt-1">
              <input type="checkbox" class="h-8 w-8 rounded border-2 border-neutral-400" />
            </label>
            <div>
              <a href="product-1.html" class="wire-box mb-4 block aspect-[1.15/1] border border-neutral-400"></a>
              <h2 class="mb-3 text-base font-bold">Price</h2>
              <div class="mb-5 h-3 w-2/3 rounded-sm bg-neutral-200"></div>
              <a
                 href="step-1.html"
                class="flex h-12 w-full items-center justify-center rounded border border-neutral-500 bg-neutral-500 text-sm font-bold text-neutral-50"
              >
                 Primary Action
              </a>
            </div>
          </article>

          <article class="grid grid-cols-[32px_1fr] gap-4">
            <label class="mt-1">
              <input type="checkbox" class="h-8 w-8 rounded border-2 border-neutral-400" />
            </label>
            <div>
              <a href="product-2.html" class="wire-box mb-4 block aspect-[1.15/1] border border-neutral-400"></a>
              <h2 class="mb-3 text-base font-bold">Price</h2>
              <div class="mb-5 h-3 w-2/3 rounded-sm bg-neutral-200"></div>
              <a
                 href="step-1.html"
                class="flex h-12 w-full items-center justify-center rounded border border-neutral-500 bg-neutral-500 text-sm font-bold text-neutral-50"
              >
                 Primary Action
              </a>
            </div>
          </article>

          <article class="grid grid-cols-[32px_1fr] gap-4">
            <label class="mt-1">
              <input type="checkbox" class="h-8 w-8 rounded border-2 border-neutral-400" />
            </label>
            <div>
              <a href="product-3.html" class="wire-box mb-4 block aspect-[1.15/1] border border-neutral-400"></a>
              <h2 class="mb-3 text-base font-bold">Price</h2>
              <div class="mb-5 h-3 w-2/3 rounded-sm bg-neutral-200"></div>
              <a
                 href="step-1.html"
                class="flex h-12 w-full items-center justify-center rounded border border-neutral-500 bg-neutral-500 text-sm font-bold text-neutral-50"
              >
                 Primary Action
              </a>
            </div>
          </article>
        </div>
      </section>

      <section class="px-10 py-10" data-req="REQ-STEPS">
        <div class="grid gap-5 md:grid-cols-4" aria-label="Progress steps">
          <a href="step-1.html" class="flex items-center gap-4 text-base font-bold"><span>Step 1</span><span class="h-0.5 flex-1 bg-neutral-400"></span></a>
          <a href="step-2.html" class="flex items-center gap-4 text-base font-bold"><span>Step 2</span><span class="h-0.5 flex-1 bg-neutral-400"></span></a>
          <a href="step-3.html" class="flex items-center gap-4 text-base font-bold"><span>Step 3</span><span class="h-0.5 flex-1 bg-neutral-400"></span></a>
          <a href="step-4.html" class="flex items-center gap-4 text-base font-bold"><span>Step 4</span><span class="h-0.5 flex-1 bg-neutral-400"></span></a>
        </div>
      </section>
    </div>
  </body>
</html>
```

Adapt the sample structure to the requested screens, but preserve the same grayscale palette, typography, spacing rhythm, placeholder construction, real control elements, and overall unfinished wireframe character.

Do not copy sample sections mechanically. Only include structures that are actually needed for the requested website.

Use this sample as the default website rendering model for visual treatment only. The generated site should reflect only BRD and sitemap-defined structure.

## Text Suppression Rules

For lo-fi output, suppress detailed copy aggressively.

1. Replace page-specific marketing or UX copy with short labels.
2. Replace realistic button labels like `Create New Invoice` with broader labels like `Primary Action` unless the exact action wording is structurally important.
3. Replace form labels and helper text with short placeholders such as `Field`, `Input`, `Dropdown`, `Checkbox Group`, or `Notes`.
4. Replace table contents with a table outline, a header placeholder row, or a single `Table` label.
5. Replace list items or cards with repeated placeholder blocks instead of real content.
6. Do not write body paragraphs unless they are necessary to explain a required content region.
7. If a requirement says a page shows analytics, approvals, or history, render `Chart Placeholder`, `Approval List`, or `History Table` instead of realistic sample content.
8. If a requirement says a button exists, prefer `Primary Action` or `Secondary Action` unless the exact label is essential to understand the flow.

## Good Lo-Fi Examples

- `Header`
- `Sidebar Nav`
- `Page Title`
- `Search`
- `Filters`
- `Primary Action`
- `Card Row`
- `Chart Placeholder`
- `Data Table`
- `Footer`

## Bad Lo-Fi Examples

- `Welcome back, Sarah. Here is your revenue performance for Q4.`
- `Download Monthly Audit Trail Report`
- realistic names, dates, prices, metrics, addresses, or body copy
- full paragraph descriptions inside cards, tables, dialogs, or banners

## Structural Mapping Rule

Split lo-fi outputs into two layers:

1. Visible HTML layer: shape, regions, placeholders, short component labels, and real interactive controls.
2. Traceability layer: requirement meaning, behavior, assumptions, and mapping captured through `data-*` attributes or HTML comments.

Do not collapse these two layers into one.

## Wireframe Style Guidance

Aim for the visual language of the provided grayscale wireframe reference:

1. Boxes and regions should be outlined clearly.
2. Buttons should usually be medium-gray filled rectangles with simple labels.
3. Images, charts, and tables should usually be represented by labeled placeholders rather than realistic content.
4. Dense forms should show field group placement with real inputs, not static fake controls.
5. Use real text only where the specific wording is structurally important.
6. If the result looks close to a finished UI, simplify it further before returning it.
7. If you can replace visible text with a shorter component label without losing the structure, do so.
8. Use repeated cards, bars, grids, and framed placeholders to communicate hierarchy quickly.
9. Favor calm, repeatable patterns over bespoke composition so every output from this skill feels like part of the same wireframe kit.
10. Interactive affordances should improve reviewability without making the wireframe look polished or branded.
11. Structural accuracy is more important than visual variety. Missing non-required decoration is acceptable; invented features are not.
12. Avoid one-off experimental sections that break the standardized wireframe language shown in the sample template.

## Output Contract

Return wireframe website artifacts as HTML files only.

Keep wireframes intentionally prototypical so business stakeholders can make quick structural decisions.

1. `files`: a list containing one HTML file with filename and contents
2. Keep all BRD and sitemap content inside that single file
3. Link related sections with in-page anchors where navigation is implied

Do not return Markdown documentation outside the HTML.
If assumptions are necessary, include them as brief HTML comments near the relevant section or at the top of the file.

## Quality Checks

Before finalizing, confirm:

1. Every major UI block has a reason to exist.
2. The screen or screens align to real sitemap locations.
3. Key BRD requirements are visibly represented.
4. The HTML remains simple enough to evolve into higher fidelity later.
5. The visual output reads as a wireframe rather than a nearly finished mockup.
6. Text has been minimized to labels and essential structural content.
7. No section contains detailed product copy unless it is structurally mandatory.
8. The typography, grayscale palette, spacing rhythm, and placeholder treatment match the standardized system in this skill.
9. Visible controls are real interactive HTML elements.
10. Related screens are represented as separate stacked sections or in-page toggles instead of separate linked pages when a multi-step flow is implied.
11. No unsupported sections or widgets have been invented.
12. No page includes elements like maps, charts, or promo modules unless explicitly justified by the BRD or sitemap.
12. The generated pages collectively read like a coherent grayscale wireframe website built from the sample visual style.
