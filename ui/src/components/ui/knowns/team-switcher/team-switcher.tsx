"use client";
/** @registry name="team-switcher" type="ui" title="Team switcher" description="Switch between teams or workspaces: a trigger with the team mark, plan and member count, a menu with roles, a check on the current team, search for long lists, Cmd or Ctrl+1..9 shortcuts, pending invites with Accept and Create team. Folds to an icon for a rail." */

/**
 * TeamSwitcher: the current team as a trigger (mark, name, plan and member count, chevron) and a menu to pick
 * another, accept an invite or create one. Above `searchThreshold` teams the menu opens with a search field.
 * Keyboard: focus sits on the list (or the search field) and the active row is aria-activedescendant; arrows,
 * Home, End, type-ahead, Enter, Esc (clears the search first, then closes), Tab closes. Cmd or Ctrl + 1..9
 * switches to that team from anywhere on the page while `shortcuts` is on. `collapsed` shows the mark only, for
 * a rail. `expanded` shows the list open in the flow as a radiogroup, for a settings page or a wide panel.
 * Logic lives in team-switcher-utils.ts.
 */
import { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore, type ComponentType, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { cn } from "@/lib/knowns/utils";
import { MOTION, MotionStyle, RowShell, SwapText, prefersReducedMotion, useChangeCount, useMotionList } from "@/lib/knowns/motion";
import { Avatar } from "../avatar";
import { GlideHighlight, useGlide } from "../menu";
import { Spinner } from "../spinner";
import { Tooltip } from "../tooltip";
import { FLOAT_FADE, FLOAT_SURFACE, useFloating } from "../use-floating";
import {
  buildTeamEntries,
  entryText,
  inviteLine,
  shortcutIndex,
  shortcutLabel,
  showsSearch,
  startEntry,
  stepTeamEntry,
  teamInitials,
  teamMenuKey,
  teamRowLine,
  teamSubline,
  typeAhead,
  type InviteLike,
  type TeamEntry,
  type TeamLike,
} from "./team-switcher-utils";

export { filterTeams, memberCount, shortcutIndex, shortcutLabel, teamInitials, teamSubline } from "./team-switcher-utils";

/* ── Types ── */

export interface Team extends TeamLike {
  /** Logo URL. */
  src?: string;
  /** A mark of your own (an svg), drawn in the square. */
  icon?: ReactNode;
  /** A CSS background (a colour or a gradient) for a square mark, used when there is no `src`. With `icon`, the icon is drawn on it in white. */
  swatch?: string;
}

export interface TeamInvite extends InviteLike {
  team: Team;
}

export interface TeamSwitcherProps {
  teams: Team[];
  /** Id of the current team. */
  value: string;
  onChange?: (id: string) => void;
  /** Shows a Create row at the bottom. */
  onCreate?: () => void;
  createLabel?: string;
  /** Pending invitations, listed under the teams with an Accept button. */
  invites?: TeamInvite[];
  /** Accept an invite. A returned promise keeps the menu open with a spinner on that row until it settles. */
  onAcceptInvite?: (id: string) => unknown;
  /** Accessible name of the menu, and of the trigger when collapsed. Default "Switch team". */
  label?: string;
  /** Small label over the team rows. Default "Teams". */
  groupLabel?: string;
  /** Small label over the invite rows. Default "Invitations". */
  invitesLabel?: string;
  /** Show a search field when there are more teams than this. Default 6; false never. */
  searchThreshold?: number | false;
  searchPlaceholder?: string;
  /** Cmd (Mac) or Ctrl + 1..9 switch to the first nine teams from anywhere on the page, and the menu shows the keys. Default true. */
  shortcuts?: boolean;
  /** Mark only, for a rail: the name is the trigger's accessible name and its tooltip. */
  collapsed?: boolean;
  /** The list open in the flow, as a radiogroup under the current team, instead of in a menu. */
  expanded?: boolean;
  /** Horizontal alignment of the menu to the trigger. Default "start". */
  align?: "start" | "end";
  /** Side the menu opens on. Default "auto" (below or above), or "right" when collapsed. */
  side?: "auto" | "bottom" | "top" | "right";
  /** Menu width in px. Default 288 (never wider than the screen less 16px). */
  width?: number;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /**
   * Wraps the trigger's text and chevron. A host that animates them itself passes its own wrapper (the sidebar
   * fades them out in its rail); with a wrapper the text always renders and `collapsed` only names the trigger.
   */
  textWrap?: ComponentType<{ children: ReactNode; className?: string }>;
  className?: string;
}

/* ── Small parts ── */

const MARK = { xs: "size-5 rounded-md", sm: "size-6 rounded-md", md: "size-8 rounded-[9px]" } as const;

/** A team's square mark: its swatch, its logo or icon, or its initials. Decorative. */
export function TeamMark({ team, size = "md", className }: { team: Team; size?: "xs" | "sm" | "md"; className?: string }) {
  if (team.swatch && !team.src) {
    // A swatch tile, with the icon drawn on it in white when there is one.
    return (
      <span aria-hidden="true" className={cn("grid flex-none place-items-center text-white [&_svg]:size-[62%]", MARK[size], className)} style={{ background: team.swatch }}>
        {team.icon}
      </span>
    );
  }
  return <Avatar label={team.name} initials={teamInitials(team.name)} src={team.src} icon={team.icon} size={size} shape="square" decorative className={className} />;
}

const UpDown = (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="size-3.5 text-muted-foreground">
    <path d="M5 6l3-3 3 3M5 10l3 3 3-3" />
  </svg>
);
const Plus = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true" className={className}>
    <path d="M8 3.5v9M3.5 8h9" />
  </svg>
);
const Check = (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="size-4 text-foreground">
    <path d="M3.5 8.5l3 3 6-7" />
  </svg>
);
const SmallCheck = (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="size-3.5">
    <path d="M3.5 8.5l3 3 6-7" />
  </svg>
);
const SearchGlyph = (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true" className="size-3.5 flex-none text-muted-foreground">
    <circle cx="7" cy="7" r="4.25" />
    <path d="M10.25 10.25 13.5 13.5" />
  </svg>
);

const PlainWrap = ({ children, className }: { children: ReactNode; className?: string }) => <span className={cn("min-w-0", className)}>{children}</span>;

const noSubscribe = () => () => {};
const isMacPlatform = () => typeof navigator !== "undefined" && /mac|iphone|ipad/i.test(navigator.platform || navigator.userAgent);
/** A press on a row keeps focus on the list or the search field, so the keys keep working after it. */
const keepFocus = (e: { preventDefault: () => void }) => e.preventDefault();
const isPromise = (v: unknown): v is PromiseLike<unknown> => typeof (v as PromiseLike<unknown>)?.then === "function";

/* ── Component ── */

export function TeamSwitcher(props: TeamSwitcherProps) {
  return props.expanded ? <TeamSwitcherExpanded {...props} /> : <TeamSwitcherMenu {...props} />;
}

function TeamSwitcherMenu({
  teams,
  value,
  onChange,
  onCreate,
  createLabel = "Create team",
  invites,
  onAcceptInvite,
  label = "Switch team",
  groupLabel = "Teams",
  invitesLabel = "Invitations",
  searchThreshold = 6,
  searchPlaceholder = "Find a team",
  shortcuts = true,
  collapsed = false,
  align = "start",
  side,
  width = 288,
  open: openProp,
  onOpenChange,
  textWrap,
  className,
}: TeamSwitcherProps) {
  const [own, setOwn] = useState(false);
  const open = openProp ?? own;
  const setOpen = useCallback(
    (v: boolean) => {
      if (openProp === undefined) setOwn(v);
      onOpenChange?.(v);
    },
    [openProp, onOpenChange],
  );

  const baseId = useId();
  const listId = `${baseId}-list`;
  // The platform never changes: read it on the client, false on the server.
  const mac = useSyncExternalStore(noSubscribe, isMacPlatform, () => false);

  const hasSearch = showsSearch(teams.length, searchThreshold);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(-1);
  const [accepting, setAccepting] = useState<string | null>(null);

  /*
   * Motion state, all reset when the menu closes so nothing replays on the next open.
   * - done: invites accepted while open; their button shows a check and "Joined".
   * - held: the invite just accepted, kept on screen for MOTION.travel after the host drops it, so the confirm is
   *   seen; then its row folds away and the active row moves to the team it became (focusTo).
   * - fresh: teams that arrived while open; their row rises in.
   * - popId: the team that became current while open; its check pops once.
   */
  const [done, setDone] = useState<string[]>([]);
  const [held, setHeld] = useState<TeamInvite | null>(null);
  const [focusTo, setFocusTo] = useState<string | null>(null);
  const [fresh, setFresh] = useState<string[]>([]);
  const [seen, setSeen] = useState(() => teams.map((t) => t.id));
  const [popId, setPopId] = useState<string | null>(null);
  const [prevValue, setPrevValue] = useState(value);
  if (value !== prevValue) {
    setPrevValue(value);
    setPopId(open ? value : null);
  }
  const added = teams.filter((t) => !seen.includes(t.id)).map((t) => t.id);
  if (added.length) {
    setSeen([...seen, ...added]);
    if (open) setFresh([...fresh, ...added]);
  }

  const given = onAcceptInvite ? (invites ?? []) : [];
  const shownInvites = held && !given.some((i) => i.id === held.id) ? [...given, held] : given;
  const inviteRows = useMotionList(shownInvites, (i) => i.id);
  const entries = buildTeamEntries(teams, { query: hasSearch ? query : "", invites: shownInvites, create: Boolean(onCreate) });
  const current = teams.find((t) => t.id === value) ?? teams[0];
  const markTurn = useChangeCount(current?.id);
  const list = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const typed = useRef({ text: "", timer: undefined as ReturnType<typeof setTimeout> | undefined });

  const menuSide = side ?? (collapsed && !textWrap ? "right" : "auto");
  const { triggerRef, floatingRef, style: floatStyle, portalHost, closing, ready } = useFloating<HTMLButtonElement, HTMLDivElement>({ open, side: menuSide, align, offset: 6 });

  const close = useCallback(
    (refocus: boolean) => {
      setOpen(false);
      if (refocus) triggerRef.current?.focus();
    },
    [setOpen, triggerRef],
  );

  // Closed: reset in the render that closes it, so the next open starts clean.
  if (!open && (active !== -1 || query !== "" || accepting !== null || done.length || held || focusTo || fresh.length || popId)) {
    setActive(-1);
    setQuery("");
    setAccepting(null);
    setDone([]);
    setHeld(null);
    setFocusTo(null);
    setFresh([]);
    setPopId(null);
  }
  // After the hold, land on the team the invite became.
  if (focusTo && !held) {
    const i = entries.findIndex((e) => e.kind === "team" && e.team.id === focusTo);
    setFocusTo(null);
    if (i >= 0) setActive(i);
  }
  useEffect(() => {
    if (!held) return;
    const t = setTimeout(() => setHeld(null), MOTION.travel);
    return () => clearTimeout(t);
  }, [held]);
  // Opened and placed: land on the current team. Adjusted in the render that turns ready.
  const [wasReady, setWasReady] = useState(ready);
  if (ready !== wasReady) {
    setWasReady(ready);
    if (ready && active < 0) setActive(startEntry(entries, value));
  }
  useEffect(() => {
    if (!ready) return;
    (hasSearch ? search.current : list.current)?.focus({ preventScroll: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  /* Close on a press outside the trigger and the panel. */
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      const t = e.target as Element;
      if (t.closest?.(`[data-kn-team-switcher="${baseId}"]`) || triggerRef.current?.contains(t)) return;
      close(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open, close, baseId, triggerRef]);

  /* Cmd or Ctrl + 1..9 from anywhere. The latest teams and handlers are read through a ref. */
  const live = useRef({ teams, onChange, open, close, mac });
  useEffect(() => {
    live.current = { teams, onChange, open, close, mac };
  });
  useEffect(() => {
    if (!shortcuts) return;
    const onKey = (e: KeyboardEvent) => {
      const l = live.current;
      if (e.defaultPrevented || !l.onChange) return;
      const i = shortcutIndex(e, l.mac, l.teams.length);
      const team = l.teams[i];
      if (!team) return;
      e.preventDefault();
      l.onChange(team.id);
      if (l.open) l.close(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shortcuts]);

  const rowId = (i: number) => `${baseId}-row-${i}`;
  const hi = useGlide(list, ready && active >= 0 && entries[active] ? rowId(active) : null, entries.length, query);

  const accept = (id: string) => {
    const inv = given.find((i) => i.id === id);
    if (!onAcceptInvite || !inv || accepting || done.includes(id)) return;
    // Accepted: the button turns into a check and "Joined", held for a beat, then the row folds into the new team row.
    const joined = () => {
      setDone((d) => [...d, id]);
      if (!prefersReducedMotion()) setHeld(inv);
      setFocusTo(inv.team.id);
    };
    const r = onAcceptInvite(id);
    if (!isPromise(r)) return joined();
    setAccepting(id);
    Promise.resolve(r)
      .then(joined, () => {})
      .finally(() => setAccepting((a) => (a === id ? null : a)));
  };

  const pick = (e: TeamEntry | undefined) => {
    if (!e) return;
    if (e.kind === "team") {
      onChange?.(e.team.id);
      close(true);
    } else if (e.kind === "invite") accept(e.invite.id);
    else {
      close(true);
      onCreate?.();
    }
  };

  const onKeyDown = (ev: ReactKeyboardEvent<HTMLElement>) => {
    const inSearch = ev.target === search.current;
    const action = teamMenuKey(ev.key, inSearch);
    if (!action) return;
    const n = entries.length;
    switch (action) {
      case "next":
      case "prev":
        ev.preventDefault();
        setActive((a) => stepTeamEntry(n, a, action === "next" ? 1 : -1));
        return;
      case "first":
        ev.preventDefault();
        setActive(stepTeamEntry(n, -1, 1));
        return;
      case "last":
        ev.preventDefault();
        setActive(stepTeamEntry(n, -1, -1));
        return;
      case "activate":
        ev.preventDefault();
        pick(entries[active]);
        return;
      case "close":
        ev.preventDefault();
        ev.stopPropagation();
        if (inSearch && query) {
          setQuery("");
          setActive(startEntry(buildTeamEntries(teams, { invites: shownInvites, create: Boolean(onCreate) }), value));
        } else close(true);
        return;
      case "tab":
        triggerRef.current?.focus();
        setOpen(false);
        return;
      case "type": {
        if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
        ev.preventDefault();
        const t = typed.current;
        clearTimeout(t.timer);
        t.text += ev.key.toLowerCase();
        t.timer = setTimeout(() => (t.text = ""), 500);
        const i = typeAhead(
          entries.map((e) => entryText(e, createLabel)),
          active,
          t.text,
        );
        if (i >= 0) setActive(i);
        return;
      }
    }
  };
  useEffect(() => () => clearTimeout(typed.current.timer), []);

  if (!current) return null;

  /* ── Trigger ── */

  const Wrap = textWrap ?? PlainWrap;
  const showText = Boolean(textWrap) || !collapsed;
  const sub = teamSubline(current);
  const trigger = (
    <button
      ref={triggerRef}
      type="button"
      aria-haspopup={hasSearch ? "listbox" : "menu"}
      aria-expanded={open}
      aria-controls={open ? listId : undefined}
      aria-label={collapsed ? [current.name, sub, label].filter(Boolean).join(", ") : undefined}
      onClick={() => setOpen(!open)}
      onKeyDown={(e) => {
        if (open || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) return;
        e.preventDefault();
        setOpen(true);
      }}
      className={cn(
        "flex min-w-0 items-center rounded-[10px] text-left outline-none select-none",
        "transition-colors duration-(--kn-dur-fast) ease-(--kn-ease-out) hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring/50 aria-expanded:bg-muted/60",
        showText ? "h-11 w-full gap-2.5 px-1.5" : "size-10 justify-center",
        className,
      )}
    >
      {/* The mark pops in when the team changes (a few times a day), never on first render. */}
      <span key={markTurn} data-kn-m={markTurn > 0 ? "pop" : undefined} className="flex flex-none">
        <TeamMark team={current} size="md" />
      </span>
      {showText && (
        <>
          <Wrap className="flex flex-1 flex-col leading-tight">
            {/* SwapText is inline-block while it plays: the column lives in its own span so the lines never sit side by side. */}
            <SwapText value={current.id} className="w-full min-w-0">
              <span className="flex min-w-0 flex-col">
                <span className="truncate text-[13px] font-semibold text-foreground">{current.name}</span>
                {sub && <span className="truncate text-[11.5px] text-muted-foreground">{sub}</span>}
              </span>
            </SwapText>
          </Wrap>
          <Wrap className="flex">{UpDown}</Wrap>
        </>
      )}
    </button>
  );

  /* ── Panel ── */

  const listbox = hasSearch;
  const activeId = active >= 0 && entries[active] ? rowId(active) : undefined;
  const rowClass = "relative flex min-h-10 cursor-default items-center gap-2.5 rounded-[8px] px-2 py-1.5 text-left outline-none select-none";
  const label11 = "px-2 pt-1.5 pb-1 text-[11px] font-medium text-muted-foreground";
  const firstInvite = entries.findIndex((e) => e.kind === "invite");
  const createIndex = entries.findIndex((e) => e.kind === "create");
  const teamRows = entries.flatMap((e, i) => (e.kind === "team" ? [{ e, i }] : []));
  const noMatch = hasSearch && query.trim() !== "" && teamRows.length === 0;

  const teamRow = (team: TeamLike & Team, index: number, i: number) => {
    const isCurrent = team.id === current.id;
    const line = teamRowLine(team);
    const keys = shortcuts && onChange ? shortcutLabel(index, mac) : null;
    const pop = isCurrent && popId === team.id;
    // A team that arrived while the menu is open (an accepted invite) rises in once. On the row itself, not a wrapper,
    // so the highlight measures it where it lands.
    const arrived = fresh.includes(team.id);
    return (
      <div
        key={team.id}
        data-kn-m={arrived ? "arrive" : undefined}
        id={rowId(i)}
        role={listbox ? "option" : "menuitemradio"}
        aria-checked={listbox ? undefined : isCurrent}
        aria-selected={listbox ? active === i : undefined}
        aria-current={listbox && isCurrent ? "true" : undefined}
        aria-keyshortcuts={keys ? `${mac ? "Meta" : "Control"}+${index + 1}` : undefined}
        tabIndex={-1}
        onMouseDown={keepFocus}
        onPointerMove={() => active !== i && setActive(i)}
        onClick={() => pick({ kind: "team", team, index })}
        className={rowClass}
      >
        <TeamMark team={team} size="sm" />
        <span className="flex min-w-0 flex-1 flex-col leading-tight">
          <span className="truncate text-[13px] font-medium text-foreground">{team.name}</span>
          {line && <span className="truncate text-[11.5px] text-muted-foreground">{line}</span>}
        </span>
        {keys && (
          <kbd aria-hidden="true" className="flex-none font-sans text-[11.5px] tracking-wide text-muted-foreground tabular-nums">
            {keys}
          </kbd>
        )}
        <span key={pop ? "pop" : "still"} data-kn-m={pop ? "pop" : undefined} className="grid size-4 flex-none place-items-center">
          {isCurrent && Check}
        </span>
      </div>
    );
  };

  const inviteRow = (inv: TeamInvite, i: number) => {
    const busy = accepting === inv.id;
    const joined = done.includes(inv.id);
    return (
      <div
        key={inv.id}
        id={i >= 0 ? rowId(i) : undefined}
        role={listbox ? "option" : "menuitem"}
        aria-selected={listbox ? active === i : undefined}
        aria-disabled={busy || joined || undefined}
        aria-label={`Accept invite to ${inv.team.name}${inv.role ? ` as ${inv.role}` : ""}`}
        tabIndex={-1}
        onMouseDown={keepFocus}
        onPointerMove={() => i >= 0 && active !== i && setActive(i)}
        onClick={() => accept(inv.id)}
        className={rowClass}
      >
        <TeamMark team={inv.team} size="sm" />
        <span className="flex min-w-0 flex-1 flex-col leading-tight">
          <span className="truncate text-[13px] font-medium text-foreground">{inv.team.name}</span>
          <span className="truncate text-[11.5px] text-muted-foreground">{inviteLine(inv)}</span>
        </span>
        <span
          aria-hidden="true"
          className={cn(
            "inline-flex h-6 flex-none items-center gap-1 rounded-[7px] px-2 text-[12px] font-medium",
            "transition-colors duration-(--kn-dur-fast) ease-(--kn-ease-out) motion-reduce:transition-none",
            joined ? "bg-emerald-500/12 text-emerald-700 dark:text-emerald-300" : "bg-primary text-primary-foreground",
          )}
        >
          {busy && <Spinner label="" className="size-3" />}
          {/* Rare confirm: the check pops from 0.3 past its size and settles, the word rises into place. */}
          {joined && (
            <span data-kn-m="confirm" className="grid place-items-center">
              {SmallCheck}
            </span>
          )}
          <SwapText value={joined}>{joined ? "Joined" : "Accept"}</SwapText>
        </span>
        {(busy || joined) && (
          <span className="sr-only" role="status">
            {joined ? `Joined ${inv.team.name}` : `Joining ${inv.team.name}`}
          </span>
        )}
      </div>
    );
  };

  const panel =
    open || closing ? (
      <div
        ref={floatingRef}
        data-kn-team-switcher={baseId}
        data-state={closing ? "closed" : "open"}
        style={{ ...floatStyle, width: `min(${width}px, calc(100vw - 16px))` }}
        className={cn("z-50 flex max-h-[min(440px,80vh)] flex-col overflow-hidden p-1", FLOAT_SURFACE, FLOAT_FADE)}
      >
        {hasSearch && (
          <div className="flex h-9 flex-none items-center gap-2 border-b px-2.5 pb-1">
            {SearchGlyph}
            <input
              ref={search}
              type="text"
              role="combobox"
              aria-label={label}
              aria-expanded="true"
              aria-controls={listId}
              aria-autocomplete="list"
              aria-activedescendant={activeId}
              autoComplete="off"
              spellCheck={false}
              value={query}
              placeholder={searchPlaceholder}
              onChange={(e) => {
                const q = e.target.value;
                setQuery(q);
                const next = buildTeamEntries(teams, { query: q, invites: shownInvites, create: Boolean(onCreate) });
                setActive(next.length ? 0 : -1);
              }}
              onKeyDown={onKeyDown}
              className="h-8 min-w-0 flex-1 bg-transparent text-[13.5px] text-foreground outline-none placeholder:text-muted-foreground"
            />
          </div>
        )}
        <div
          ref={list}
          id={listId}
          role={listbox ? "listbox" : "menu"}
          tabIndex={listbox ? undefined : -1}
          aria-label={label}
          aria-activedescendant={listbox ? undefined : activeId}
          onKeyDown={listbox ? undefined : onKeyDown}
          className="relative flex min-h-0 flex-col overflow-y-auto overscroll-contain outline-none"
        >
          <GlideHighlight hi={hi} />
          <div role="group" aria-label={groupLabel} className="flex flex-col">
            <div aria-hidden="true" className={label11}>
              {groupLabel}
            </div>
            {teamRows.map(({ e, i }) => (e.kind === "team" ? teamRow(e.team, e.index, i) : null))}
            {noMatch && (
              <div role="status" className="px-2 py-2.5 text-[12.5px] text-muted-foreground">
                No team matches “{query.trim()}”
              </div>
            )}
          </div>
          {(firstInvite >= 0 || inviteRows.length > 0) && (
            // When the last invite leaves, the heading and separator fold with it in one shell, so no empty heading is left behind.
            <RowShell as="div" row={{ entering: false, exiting: firstInvite < 0 }}>
              <div role="group" aria-label={invitesLabel} className="flex flex-col">
                <div role="separator" aria-hidden="true" className="mx-2 my-1 h-px bg-border" />
                <div aria-hidden="true" className={label11}>
                  {invitesLabel}
                </div>
                {inviteRows.map((r) => {
                  const i = entries.findIndex((e) => e.kind === "invite" && e.invite.id === r.key);
                  // Only a removal is animated (the row folds away); an invite that appears is shown at once.
                  return (
                    <RowShell key={r.key} as="div" row={{ entering: false, exiting: firstInvite >= 0 && (r.exiting || i < 0) }}>
                      {inviteRow(r.item, r.exiting ? -1 : i)}
                    </RowShell>
                  );
                })}
              </div>
            </RowShell>
          )}
          {createIndex >= 0 && (
            <>
              <div role="separator" aria-hidden="true" className="mx-2 my-1 h-px bg-border" />
              <div
                id={rowId(createIndex)}
                role={listbox ? "option" : "menuitem"}
                aria-selected={listbox ? active === createIndex : undefined}
                tabIndex={-1}
                onMouseDown={keepFocus}
                onPointerMove={() => active !== createIndex && setActive(createIndex)}
                onClick={() => pick({ kind: "create" })}
                className={cn(rowClass, "min-h-9")}
              >
                <span aria-hidden="true" className="grid size-6 flex-none place-items-center rounded-md border border-dashed border-[color-mix(in_srgb,var(--foreground)_22%,transparent)] text-muted-foreground">
                  <Plus className="size-3.5" />
                </span>
                <span className="truncate text-[13px] font-medium text-foreground">{createLabel}</span>
              </div>
            </>
          )}
        </div>
      </div>
    ) : null;

  return (
    <>
      <MotionStyle />
      {collapsed && !textWrap ? (
        <Tooltip content={current.name} description={sub || undefined} side="right">
          {trigger}
        </Tooltip>
      ) : (
        trigger
      )}
      {panel && portalHost ? createPortal(panel, portalHost) : null}
    </>
  );
}

/** The list open in the flow: the current team on top, then a radiogroup where the arrows pick. */
function TeamSwitcherExpanded({ teams, value, onChange, onCreate, createLabel = "Create team", label = "Switch team", className }: TeamSwitcherProps) {
  const current = teams.find((t) => t.id === value) ?? teams[0];
  if (!current) return null;
  return (
    <div className={cn("flex flex-col overflow-hidden rounded-xl border bg-card shadow-sm", className)}>
      <div className="flex h-12 items-center gap-2.5 border-b px-2.5">
        <TeamMark team={current} size="md" />
        <span className="min-w-0 flex-1 truncate text-[13px] font-semibold text-foreground">{current.name}</span>
        {UpDown}
      </div>
      <div
        role="radiogroup"
        aria-label={label}
        className="flex flex-col gap-0.5 p-1.5"
        onKeyDown={(e: ReactKeyboardEvent<HTMLDivElement>) => {
          // Radio semantics: the arrows move to the next team and pick it; Home and End jump to the ends.
          const keys = ["ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft", "Home", "End"];
          if (!keys.includes(e.key)) return;
          const ids = teams.map((t) => t.id);
          const at = ids.indexOf(current.id);
          const to = e.key === "Home" ? 0 : e.key === "End" ? ids.length - 1 : (at + (e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : -1) + ids.length) % ids.length;
          e.preventDefault();
          const next = ids[to];
          if (next !== undefined) onChange?.(next);
          e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]')[to]?.focus();
        }}
      >
        {teams.map((t) => {
          const line = teamSubline(t);
          return (
            <button
              key={t.id}
              type="button"
              role="radio"
              aria-checked={t.id === current.id}
              tabIndex={t.id === current.id ? 0 : -1}
              onClick={() => onChange?.(t.id)}
              className={cn(
                "flex min-w-0 items-center gap-2.5 rounded-lg px-1.5 py-1.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50",
                "transition-colors duration-(--kn-dur-fast) ease-(--kn-ease-out)",
                t.id === current.id ? "bg-muted" : "hover:bg-muted/60",
              )}
            >
              <TeamMark team={t} size="md" />
              <span className="flex min-w-0 flex-col leading-tight">
                <span className="truncate text-[13px] font-medium text-foreground">{t.name}</span>
                {line && <span className="truncate text-[11.5px] text-muted-foreground">{line}</span>}
              </span>
            </button>
          );
        })}
        {onCreate && (
          <button
            type="button"
            onClick={onCreate}
            className="flex min-w-0 items-center gap-2.5 rounded-lg px-1.5 py-1.5 text-left outline-none transition-colors duration-(--kn-dur-fast) ease-(--kn-ease-out) hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring/50"
          >
            <span aria-hidden="true" className="grid size-8 flex-none place-items-center rounded-[9px] bg-muted text-foreground">
              <Plus className="size-4" />
            </span>
            <span className="truncate text-[13px] font-medium text-foreground">{createLabel}</span>
          </button>
        )}
      </div>
    </div>
  );
}

export default TeamSwitcher;
