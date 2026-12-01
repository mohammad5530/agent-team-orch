# Theming

Knowns UI reads the shadcn/ui tokens, so the project's colours and dark mode carry over. Change tokens, not component classes.

## shadcn tokens it reads

| Token | Use |
| --- | --- |
| `--background`, `--foreground` | Page and text. Most hairlines and quiet fills are mixed from `--foreground`. |
| `--card`, `--popover` | Cards, panels, dialogs, popovers. |
| `--muted`, `--muted-foreground` | Quiet fills and secondary text. |
| `--primary`, `--primary-foreground` | Primary buttons and checked controls. |
| `--chart-1` to `--chart-5` | Chart series. Set on `:root` or a container to restyle every chart inside. |
| `--ring` | Focus rings. |
| `--font-sans`, `--font-mono` | Text, and code and numbers. |

## Knowns tokens

| Token | Use |
| --- | --- |
| `--kn-accent`, `--kn-accent-foreground` | The single highlight of Button, Progress, Switch, Checkbox, Segmented Control and the accent tone. Unset by default, so components fall back to `--primary`. Set it on any element to recolour that region. |
| `--kn-dur-fast`, `--kn-dur`, `--kn-dur-slow`, `--kn-dur-travel`, `--kn-dur-celebrate` | Motion durations, 120, 180, 280, 420 and 760 ms. See motion.md. |
| `--kn-ease-out`, `--kn-ease-inout` | Motion easings. |

Knowns UI adds only `--kn-*` variables and `kn-*` keyframes. It never overrides shadcn tokens or Tailwind defaults.

## Dark mode

Components use Tailwind's `dark:` variant on a `.dark` class, as shadcn projects do:

```css
@custom-variant dark (&:is(.dark *));
```

Set the class before first paint (an inline script reading a cookie or `prefers-color-scheme`) so the page does not flash. Check every screen in both themes.

## Other

- Agent and series colours come from one palette in `lib/knowns/status.ts`. Edit it there to restyle every view.
- Radius is a fixed family (8, 12, 16 px) so Knowns pieces match each other. The project's `--radius` still drives its own shadcn components.
- Scroll areas: `kn-scroll` (thin, always visible), `kn-scroll-auto` (fainter until hover), `kn-scroll-fade-x` (edge fade on horizontal scrollers).
