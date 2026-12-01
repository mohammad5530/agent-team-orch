export interface TeamLike {
  id: string;
  name: string;
  /** Plan name, e.g. "Pro". */
  plan?: string;
  /** Your role in the team, e.g. "Owner". */
  role?: string;
  /** Member count. */
  members?: number;
  /** A free second line, used when there is no plan, role or member count. */
  description?: string;
}

export interface InviteLike {
  id: string;
  team: TeamLike;
  /** Who sent it, e.g. "Linh Tran". */
  invitedBy?: string;
  /** The role you are invited as. */
  role?: string;
}

/** One stop for the arrow keys: a team, a pending invite, or the create row. */
export type TeamEntry = { kind: "team"; team: TeamLike; index: number } | { kind: "invite"; invite: InviteLike } | { kind: "create" };

/** Initials for a mark without a picture: the first letter of the first two words ("Northwind Labs" is "NL"). */
export function teamInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  return words
    .slice(0, words.length > 1 ? 2 : 1)
    .map((w) => [...w][0])
    .join("")
    .toUpperCase();
}

/** "1 member", "12 members", "1,204 members". */
export function memberCount(n: number): string {
  return `${n.toLocaleString("en-US")} ${n === 1 ? "member" : "members"}`;
}

/** The trigger's second line: plan and member count, or the description. Empty when there is none. */
export function teamSubline(t: TeamLike): string {
  const parts = [t.plan, t.members !== undefined ? memberCount(t.members) : undefined].filter(Boolean);
  return parts.length ? parts.join(" · ") : (t.description ?? "");
}

/** A menu row's second line: role and plan, or the description. */
export function teamRowLine(t: TeamLike): string {
  const parts = [t.role, t.plan].filter(Boolean);
  return parts.length ? parts.join(" · ") : (t.description ?? "");
}

/** An invite row's second line: the role offered first (it survives truncation), then who invited you. */
export function inviteLine(i: InviteLike): string {
  return [i.role, i.invitedBy ? `Invited by ${i.invitedBy}` : "Invited"].filter(Boolean).join(" · ");
}

/** Teams whose name, plan or role contains the query (case and accents ignored). The order is kept. */
export function filterTeams<T extends TeamLike>(teams: T[], query: string): T[] {
  const fold = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const q = fold(query.trim());
  if (!q) return teams;
  return teams.filter((t) => [t.name, t.plan, t.role].some((s) => s && fold(s).includes(q)));
}

/** Whether the search field is shown: more teams than `threshold`. `false` never shows it. */
export function showsSearch(count: number, threshold: number | false): boolean {
  return threshold !== false && count > threshold;
}

/**
 * The rows in arrow-key order: the (filtered) teams, then the invites, then Create. While a search query is typed
 * only the matching teams are listed; invites and Create stay so the end of the list never jumps. `index` is the
 * team's place in the full list, which is what its shortcut number follows.
 */
export function buildTeamEntries(teams: TeamLike[], o: { query?: string; invites?: InviteLike[]; create?: boolean }): TeamEntry[] {
  const shown = filterTeams(teams, o.query ?? "");
  return [
    ...shown.map((team): TeamEntry => ({ kind: "team", team, index: teams.indexOf(team) })),
    ...(o.invites ?? []).map((invite): TeamEntry => ({ kind: "invite", invite })),
    ...(o.create ? [{ kind: "create" } as TeamEntry] : []),
  ];
}

/** Next row from `from` in direction `dir`, looping. -1 for an empty list. */
export function stepTeamEntry(count: number, from: number, dir: 1 | -1): number {
  if (count <= 0) return -1;
  if (from < 0) return dir === 1 ? 0 : count - 1;
  return (((from + dir) % count) + count) % count;
}

/** The row to land on when the menu opens: the current team, else the first row. */
export function startEntry(entries: TeamEntry[], value: string): number {
  const i = entries.findIndex((e) => e.kind === "team" && e.team.id === value);
  return i >= 0 ? i : entries.length ? 0 : -1;
}

/** Text a row is matched by when typing ahead. */
export function entryText(e: TeamEntry, createLabel: string): string {
  return e.kind === "team" ? e.team.name : e.kind === "invite" ? e.invite.team.name : createLabel;
}

/**
 * Type-ahead: the first row after `from` whose text starts with `query`, looping. Repeating one letter ("nnn")
 * cycles through the rows that start with it; a longer query keeps the current row while it still matches.
 */
export function typeAhead(texts: string[], from: number, query: string): number {
  const q = query.toLowerCase();
  if (!q) return -1;
  const same = q.length > 1 && [...q].every((c) => c === q[0]);
  const needle = same ? (q[0] ?? q) : q;
  const n = texts.length;
  const start = needle.length > 1 ? Math.max(from, 0) : from + 1;
  for (let k = 0; k < n; k++) {
    const i = (((start + k) % n) + n) % n;
    if ((texts[i] ?? "").trim().toLowerCase().startsWith(needle)) return i;
  }
  return -1;
}

export type TeamKey = "next" | "prev" | "first" | "last" | "activate" | "close" | "tab" | "type" | null;

/**
 * What a key does in the open menu. `search`: focus is in the search field, so Home, End, Space and letters
 * edit the query instead of moving.
 */
export function teamMenuKey(key: string, search: boolean): TeamKey {
  switch (key) {
    case "ArrowDown":
      return "next";
    case "ArrowUp":
      return "prev";
    case "Home":
    case "PageUp":
      return search && key === "Home" ? null : "first";
    case "End":
    case "PageDown":
      return search && key === "End" ? null : "last";
    case "Enter":
      return "activate";
    case " ":
      return search ? null : "activate";
    case "Escape":
      return "close";
    case "Tab":
      return "tab";
    default:
      return !search && key.length === 1 ? "type" : null;
  }
}

/**
 * The team a shortcut picks: Cmd + 1..9 on a Mac, Ctrl + 1..9 elsewhere, no Shift or Alt. Returns the 0-based
 * team index, or -1 when the event is not a shortcut or there is no team at that number.
 */
export function shortcutIndex(e: { key: string; metaKey: boolean; ctrlKey: boolean; altKey: boolean; shiftKey: boolean }, mac: boolean, count: number): number {
  if (e.altKey || e.shiftKey) return -1;
  if (mac ? !e.metaKey || e.ctrlKey : !e.ctrlKey || e.metaKey) return -1;
  if (!/^[1-9]$/.test(e.key)) return -1;
  const i = Number(e.key) - 1;
  return i < count ? i : -1;
}

/** The label shown for a shortcut: "⌘1" on a Mac, "Ctrl 1" elsewhere. Null past the ninth team. */
export function shortcutLabel(index: number, mac: boolean): string | null {
  if (index < 0 || index > 8) return null;
  return mac ? `⌘${index + 1}` : `Ctrl ${index + 1}`;
}
