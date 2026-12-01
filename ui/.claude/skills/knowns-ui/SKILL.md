---
name: knowns-ui
description: Use when building UI for AI products (agent views, chat, tool calls, dashboards, settings, marketing pages) with Knowns UI, a shadcn registry for React 19 and Tailwind v4.
version: 0.2.5+255
---

# Knowns UI

Knowns UI is a shadcn registry at https://ui.knowns.dev: components and blocks for AI products. React 19, Tailwind CSS v4. Installed source lands in `components/ui/knowns/` and `lib/knowns/` beside the project's own files, and is then the project's code.

## Workflow

1. **Detect setup.** Look for `components.json` with the `@knowns-ui` and `@knowns-ui-pro` registries, React 19 and Tailwind v4. Missing registries: run `npx knowns-ui@latest init -y`. Check `components/ui/knowns/` for what is already installed before adding more.
2. **Find.** Read `references/components.md` (the catalog) first. For a fresher list run `npx knowns-ui@latest list` or `search <query>`. Before writing code, read the item with `npx knowns-ui@latest view <name>`: its usage example comes first, then When to use / not, dependencies, the files `add` writes and the props. `--examples` prints every example on the docs page, `--source` the files, `--json` the raw item. Pro usage, examples and props need the key. The page at https://ui.knowns.dev/docs/<name> has the live previews.
3. **Install.** `npx knowns-ui@latest add <names...> -y`. It routes each name to the Free or the Pro registry and runs the shadcn CLI. Dependencies come with it. Never copy source from the docs by hand.
4. **Compose.** Build the screen in the project's own files from the installed parts. `references/patterns.md` has skeletons for an agent dashboard, a chat, settings and auth, and a marketing page.
5. **Verify.** Typecheck and build. Render the screen in light and dark, at phone width, and with reduced motion on. Fix what breaks in the project's code, not in the installed files.

## Rules

- Do not edit installed Knowns UI files unless the user asks. Wrap them, or pass props and `className`.
- Theme with the shadcn tokens and `--kn-accent`, never with hard-coded colours. See `references/theming.md`.
- Screens follow `references/visual.md`: type, radius, spacing, colour and the screen recipes. Take sizes from it, not from memory.
- New motion follows `references/motion.md`: the `--kn-dur*` and `--kn-ease-*` tokens, no ease-in, reduced motion respected.
- Import through the project's alias, usually `@/components/ui/knowns/<path>`. Check the file paths the install printed.
- Keep accessible names, `aria-live` regions and keyboard paths that the components ship.

## Choosing a component

- Prefer a block (a full section or screen such as `app-shell`, `screen-chat`, `settings-layout`, `hero`) when the user asks for a page; prefer a component when they ask for a piece.
- Match the data: a run of agents is `agent-graph` or a board, a single tool call is `tool-call-card`, a streamed reply is a chat message, a metric is a stat or chart.
- When two items fit, pick the one whose docs example looks closest to the request, and say which you picked and why.
- No match: build it from the base components (`button`, `card`, ...) in the project's own files.

## Gotchas

- `add` without `-y` waits on prompts; a shell without a terminal fails instead of guessing.
- shadcn skips files that already exist. Pass `-o` only when the user wants their copy replaced.
- The registry ships `knowns.css` (motion tokens, `kn-*` keyframes, scroll classes) through components.json. Keep its import in the global stylesheet.
- Components use the `.dark` class variant, as shadcn does.

## Pro

- Pro items need `KNOWNS_LICENSE_KEY` in `.env.local` or the environment. Free items need none.
- Never print, log or commit the key, and never ask the user to paste it into chat. If it is missing, tell the user to run `npx knowns-ui@latest login` themselves, or to get a key at https://ui.knowns.dev/pricing.
- 401 from the Pro registry means no key was sent; 403 means the key is wrong or expired. Say which and stop.
- Keep `.env.local` out of git.

## More

- `references/components.md`: every item, its tier and its install command.
- `references/visual.md`: read before writing markup for any screen.
- `references/theming.md`, `references/patterns.md`, `references/motion.md`: read when the task touches them.
- https://ui.knowns.dev/llms.txt: the docs index for agents. MCP server: `npx knowns-ui@latest mcp` prints the config.
