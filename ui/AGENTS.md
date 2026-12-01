<!-- knowns-ui:start -->
# Knowns UI

Knowns UI is a shadcn registry at https://ui.knowns.dev with components and blocks for AI products (agent views, chat, tool calls, dashboards, settings, marketing). React 19 and Tailwind v4. Source lands in `components/ui/knowns/` and `lib/knowns/`.

- Find: `npx knowns-ui@latest list`, `npx knowns-ui@latest search <query>`, docs at https://ui.knowns.dev/docs/<name>, index for agents at https://ui.knowns.dev/llms.txt.
- Read before you install: `npx knowns-ui@latest view <name>` prints the usage example, When to use / not, dependencies, the files it writes and the props (`--examples` for every example, `--source` for the files, `--json` for the raw item). Use it instead of `shadcn view`.
- Install: `npx knowns-ui@latest add <names...> -y`. It picks the Free or Pro registry. If `components.json` lacks the `@knowns-ui` registries, run `npx knowns-ui@latest init -y` first.
- Pro: needs `KNOWNS_LICENSE_KEY` in `.env.local`. Never print or commit it, never ask the user to paste it into chat; they run `npx knowns-ui@latest login`. 401 means no key, 403 a wrong key.
- Do not edit installed Knowns UI files unless asked. Match the look: 13px px-based type, 24 to 36px controls, hairline rings, neutral surfaces, one accent, status colours only for state (full rules: `npx knowns-ui@latest skill`, references/visual.md). Theme with shadcn tokens and `--kn-accent`. Motion uses `--kn-dur*` and `--kn-ease-*` tokens and respects reduced motion.
- MCP server: `npx knowns-ui@latest mcp --client claude|cursor|vscode` prints the config.
- Full skill with the catalog and patterns: `npx knowns-ui@latest skill`.
<!-- knowns-ui:end -->

# Arc UI

Arc UI is a second shadcn registry (https://uiarc.dev, `@uiarc` in `components.json`): charts and metric parts used on the Overview and Specs pages (`metric-card`, `donut-chart`, `bar-chart`, `usage-meter`, `stepper`, `timeline`). Source lands in `src/components/arc/`; do not edit it.

- Find and read: https://uiarc.dev/llms.txt lists every item; each has docs at https://uiarc.dev/components/<name>. About half are free; the rest need Arc Pro.
- Install: `yes n | npx shadcn@latest add @uiarc/<name> -y` (the `yes n` keeps shadcn from overwriting files that exist; without a terminal its overwrite question aborts the install silently).
- Tokens: Arc writes its design tokens on `:root` under names this app's theme already uses (`--accent`, `--background`, `--border`). Never import `components/arc/foundation.css`. `src/arc.css` is generated from it by `python ui/scripts/make_arc_css.py`: the tokens sit on a `.arc` wrapper and point at the app's theme, so Arc parts follow light and dark. Wrap every Arc part in `<Arc>` from `src/kit.tsx`, and keep Knowns parts out of that wrapper.
- Knowns UI's `add` has the same overwrite question: `yes n | npx knowns-ui@latest add <names> -y`.
