# Visual language

Read this before you write markup for a screen. It says what "looks like Knowns UI" means, so a screen you compose from installed parts matches the parts. The values are what the components themselves use.

The look in one line: quiet neutral surfaces, hairline rings instead of heavy borders, 13px product type, medium and semibold weights only, one accent, colour reserved for state.

## Start from the parts

1. Find the part: the catalog in `references/components.md`, `npx knowns-ui@latest search <query>`, or the MCP tools `search_components` and `get_component` (`get_install_instructions` gives the exact command).
2. Install it and read its docs page (https://ui.knowns.dev/docs/<name>) for props and examples. A part you installed already has the right sizes, radius and colour. Use its props and `className`; do not restyle it.
3. Build the screen from parts: a shell, a header, cards, lists, states. Where no part fits, build with the base components (`button`, `card`, `badge`, `input`) and the values below.

## Type

- Product text is set in px from a short ladder: 11, 11.5, 12, 12.5, 13, 13.5, 14, 15, 16. Body in cards is 13. Fields and md buttons are 13.5. Secondary text is 12.5. Captions and meta are 11 to 11.5.
- Titles: 15 to 16 in a card, 19 to 22 for a page, 28 to 36 only on a marketing section or a large detail page.
- Weights are `font-medium` for labels and controls, `font-semibold` for headings and numbers that matter. Two weights per block. No `font-bold`.
- Tight tracking (`tracking-tight`) from 15px up, tighter only on display sizes. Mono (`font-mono`) for ids, keys and code. `tabular-nums` for numbers in a column.
- Muted text is `text-muted-foreground`, never a grey made with low opacity. Sentence case. Prose lines about 65 characters (`max-w-prose`, or `max-w-[60ch]` for a description).

## Shape and surface

- Control heights: 24, 28, 32, 36px (`h-6` to `h-9`, xs to lg). The default is 32. A field and the button beside it match. Touch screens get 8px more.
- Radius follows size: controls 7, 8, 9, 10px (xs to lg), fields 9px, alerts and icon tiles `rounded-xl`, cards and empty states `rounded-2xl`, dots, avatars and pills `rounded-full`. One radius on a row of controls.
- Fields and secondary buttons sit on a hairline ring, not a border. Cards and panels use a 1px `border` and at most `shadow-xs`. Shadows are rare: only a floating layer (popover, dialog, dock) gets a large one. No glow, no coloured shadow.
- Surfaces step inward: page `bg-background`, cards `bg-card`, quiet wells and hovers `bg-muted` at 30 to 60%, popovers `bg-popover`. A card footer is `bg-muted/30` with a `border-t`.
- Dashed borders only for a drop target or an empty list.

## Spacing and density

- 4px grid with half steps for tight rows. Inside components: gap 1, 1.5, 2, 2.5, 3, 4. Between blocks: 5, 6, 8. Card padding `px-5`. Marketing sections `py-16` to `py-24`.
- Rows: table 32 (compact), 40 (default), 48 (roomy); sidebar and menu rows 32; top bars 56.
- Icons: 14px (`size-3.5`) in small controls, 16px (`size-4`) in default ones, a 40px tile (`size-10`, `rounded-xl bg-muted`) for a standalone icon. Every image, logo and icon has an explicit size or aspect ratio; logos share one height (24 to 28px) with `object-contain`.
- Width: wide pages `max-w-6xl`, forms and settings `max-w-2xl`, reading `max-w-3xl`.

## Colour

- Neutral tokens carry the screen: `background`, `card`, `muted`, `foreground`, `muted-foreground`, `border`. Use the shadcn tokens, never hard-coded greys.
- One accent: `--kn-accent` (falls back to `--primary`). Use it for the primary button, the selected state and one highlight. A design that breaks when the accent changes is wrong.
- Status colours mean state and nothing else: green done, amber blocked or warning, red failed, sky info or running. Use them as a 10 to 12% tint with a matching ink (`bg-emerald-500/12 text-emerald-700 dark:text-emerald-300`) on a badge, dot or icon. Do not tint a whole card. Use the `badge` tone and `status-dot` parts instead of colouring by hand.
- Text contrast 4.5:1, large text and meaningful icons 3:1, in light and dark.
- No gradients as decoration, no blobs, no glow. Backgrounds (dither, dots, grid) are opt-in, on a marketing hero only, never inside an app screen.

## Screens

- **App screen.** `app-shell` (sidebar, top bar with breadcrumb and search) around a header and content. `page-header` (Pro) gives the title, status badge, actions and tabs; without it, a 22px semibold title with a muted description and one primary button. The shell adds no page padding: wrap the content in `max-w-6xl`, `px-4 sm:px-6`, `py-6`. Give the breadcrumb to the shell or to the header, not both. On a phone the primary action keeps its label and the secondary actions collapse first (to icons, then into an overflow menu). Content in cards, `gap-6` between them.
- **Stat card.** A `card` with a 12.5px muted label, a 22px semibold `tabular-nums` value and a 12px muted note; four across from `lg`, two across from the smallest width while the value is short (a number, a price, a duration); one across only for long values (a name, a sentence). Stacking four short numbers full width wastes the first screen.
- **List or table.** A toolbar (search, filter chips, count, one primary action), then `data-table` rows with status as one badge (a dot inside it is fine; never a badge and a separate dot, never a coloured row), and pagination in a footer band.
- **Detail.** Large title with breadcrumb and status, key facts in the header meta row, one level of tabs, content in cards, an aside of facts from `lg`.
- **Form and settings.** `settings-layout`: section nav, titled sections, label-left control-right rows, a save bar for unsaved changes, a danger zone last. Labels 13px medium above fields, help text 12.5px muted, errors 12.5px red with the red ring on the field. One primary button per form.
- **Empty.** `empty`: an icon tile, a title, one sentence (inside a card, let the empty state carry the title; do not repeat it above) that says why it is empty and what to do, one primary action. After a search, give it `role="status"`.
- **Loading.** `skeleton` presets shaped like the content (text, list, profile, grid). Where no preset fits, size `skeleton` blocks like the content. Not a page spinner for content with a known layout; a spinner is for an action in flight.
- **Error.** Inline: an `alert` with the danger tone and a retry. Whole page: `error-pages` (not found, server error, maintenance), centred, plain background. Say what happened and what to do next; never a stack trace.
- **Marketing section.** One idea per section, a real component as the visual rather than a drawing, specific copy and numbers, a hero with one primary and at most one secondary action.

## Check before you finish

1. Sizes are on the ladders above: text, control height, radius, gap. Nothing is a one-off arbitrary value.
2. Colour: neutrals plus one accent; status colours only for state; no text below 4.5:1.
3. Nothing is cut off, overlapping or unevenly spaced. Look at it at phone (390px), tablet and desktop widths, light and dark.
4. Empty, loading and error states exist.
5. Copy is specific (real nouns, numbers, states), with no filler names and no hype words.
6. Focus rings are visible and the keyboard order matches the visual order.
7. Motion follows `references/motion.md`.
