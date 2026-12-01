export const MOTION = { fast: 120, base: 180, slow: 280, travel: 420, celebrate: 760 } as const;

/**
 * Three easings, no ease-in. `out` for anything that enters, leaves, opens or closes (enter and exit share it, exit
 * is just shorter); `inOut` (ease-in-out) for something already on screen that moves or resizes; `spring` (a small
 * overshoot) for a rare confirm. See .claude/skills/kn-motion.
 */
export const EASE = {
  out: "cubic-bezier(0.22, 1, 0.36, 1)",
  inOut: "cubic-bezier(0.65, 0, 0.35, 1)",
  spring: "cubic-bezier(0.34, 1.56, 0.64, 1)",
} as const;

export interface MotionRow<T> {
  item: T;
  key: string;
  /** Removed from the list but still on screen while it plays its exit. */
  exiting: boolean;
}

/**
 * The rows to render now: the new items in order, plus every previous row that is gone, kept in its old place and marked
 * `exiting` until the caller drops it. Rows already exiting stay as they are.
 */
export function mergeRows<T>(prev: MotionRow<T>[], items: T[], keyOf: (item: T) => string): MotionRow<T>[] {
  const next: MotionRow<T>[] = items.map((item) => ({ item, key: keyOf(item), exiting: false }));
  const live = new Set(next.map((r) => r.key));
  prev.forEach((row, i) => {
    if (live.has(row.key)) return;
    // Keep it after the nearest earlier row that is still there, so it leaves from where it was.
    let at = 0;
    for (let j = i - 1; j >= 0; j--) {
      const prevKey = prev[j]?.key;
      const idx = next.findIndex((r) => r.key === prevKey);
      if (idx >= 0) {
        at = idx + 1;
        break;
      }
    }
    next.splice(at, 0, { ...row, exiting: true });
  });
  return next;
}

/** Ease-out for a number count: 0 to 1 over `t` in 0..1, fast at first and settling (cubic). */
export const countCurve = (t: number) => 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);

/** The value `t` of the way from `from` to `to` on the count curve. */
export const countAt = (from: number, to: number, t: number) => from + (to - from) * countCurve(t);

/* ── Spring ─────────────────────────────────────────────────────────────────────────────────────────────────────────
   A damped spring solved in closed form, so a step of 33ms lands exactly where two of 16.5ms do: the result never
   depends on the frame rate. Velocity is in units per second. */

export interface SpringConfig {
  stiffness: number;
  damping: number;
  mass?: number;
  /** Settled when both the distance to the target and the speed are under this (units, units per second). */
  rest?: number;
}

/**
 * Two springs cover the library. `glide`: near critical (damping ratio about 0.87), for an indicator, a stack or a
 * thumb that follows the hand. `pop`: a visible bounce (about 0.40), for an arrival or a rare confirm.
 */
export const SPRING = {
  glide: { stiffness: 380, damping: 34 },
  pop: { stiffness: 500, damping: 18 },
} as const satisfies Record<string, SpringConfig>;

export interface SpringState {
  x: number;
  v: number;
}

/** Where a spring at `s`, pulled toward `target`, is `dt` ms later. */
export function stepSpring(s: SpringState, target: number, dt: number, cfg: SpringConfig): SpringState {
  const t = Math.max(0, dt) / 1000;
  const m = cfg.mass ?? 1;
  const w0 = Math.sqrt(cfg.stiffness / m);
  const zeta = cfg.damping / (2 * Math.sqrt(cfg.stiffness * m));
  const x0 = s.x - target;
  const v0 = s.v;
  if (t === 0) return { x: s.x, v: s.v };
  if (Math.abs(zeta - 1) < 1e-6) {
    const e = Math.exp(-w0 * t);
    const b = v0 + w0 * x0;
    return { x: target + e * (x0 + b * t), v: e * (b - w0 * (x0 + b * t)) };
  }
  if (zeta < 1) {
    const wd = w0 * Math.sqrt(1 - zeta * zeta);
    const a = zeta * w0;
    const e = Math.exp(-a * t);
    const c = Math.cos(wd * t);
    const sn = Math.sin(wd * t);
    const b = (v0 + a * x0) / wd;
    return { x: target + e * (x0 * c + b * sn), v: e * (-a * (x0 * c + b * sn) + (-x0 * wd * sn + b * wd * c)) };
  }
  const r = w0 * Math.sqrt(zeta * zeta - 1);
  const r1 = -zeta * w0 + r;
  const r2 = -zeta * w0 - r;
  const c2 = (v0 - r1 * x0) / (r2 - r1);
  const c1 = x0 - c2;
  const e1 = Math.exp(r1 * t);
  const e2 = Math.exp(r2 * t);
  return { x: target + c1 * e1 + c2 * e2, v: c1 * r1 * e1 + c2 * r2 * e2 };
}

/** True once the spring is close enough and slow enough to stop and snap to the target. */
export const isSettled = (s: SpringState, target: number, cfg: SpringConfig) => {
  const rest = cfg.rest ?? 0.01;
  return Math.abs(s.x - target) < rest && Math.abs(s.v) < rest;
};

/* ── Odometer ───────────────────────────────────────────────────────────────────────────────────────────────────────
   A number that turns like a counter, not text being replaced: each digit is keyed by its place counted from the
   right, so a digit that did not change is the same element and never moves, and a new leading digit does not shift
   the others. Up rolls the new digit in from below, down from above; 9 to 0 going up turns forward one step, never
   back through eight. Changed places start one after another from the right, the way a carry travels. */

/** Per-place delay of the carry, in ms. */
export const ODOMETER_STAGGER = 40;
/** The longest the carry may take from the first changed place to the last, however many places change. */
export const ODOMETER_SPREAD = 240;

export interface OdometerSlot {
  /** Stable across values: `d<place>` for a digit, `s<place>` for anything else, place counted from the right. */
  key: string;
  char: string;
  digit: boolean;
  /** Digits shown on the way, first to last: [from, ..., to]. One entry means it does not move. */
  path: number[];
  /** 1 rolls up (new digit from below), -1 rolls down. */
  dir: 1 | -1;
  /** When this place starts, in ms after the change. */
  delay: number;
  /**
   * The place is gone from the new value (a lost leading digit, or the separator before it): it rolls out to blank
   * on the carry, then its width closes. `char` is what it showed.
   */
  leave?: boolean;
}

const isDigit = (c: string) => c >= "0" && c <= "9";

/**
 * The slots for `next`, and how each digit gets there from `prev`. `dir` is the direction of the value (1 for a
 * bigger number). A place that was not a digit before (a new leading digit) rolls in from 0.
 */
export function odometerPlan(prev: string, next: string, dir: 1 | -1, stagger = ODOMETER_STAGGER, spread = ODOMETER_SPREAD): OdometerSlot[] {
  const before = new Map<number, string>();
  [...prev].reverse().forEach((c, place) => before.set(place, c));
  const chars = [...next];
  const slots: OdometerSlot[] = chars.map((char, i) => {
    const place = chars.length - 1 - i;
    if (!isDigit(char)) return { key: `s${place}`, char, digit: false, path: [], dir, delay: 0 };
    const to = Number(char);
    const was = before.get(place);
    const from = was !== undefined && isDigit(was) ? Number(was) : 0;
    const path = [from];
    for (let d = from; d !== to; ) path.push((d = (d + dir + 10) % 10));
    return { key: `d${place}`, char, digit: true, path, dir, delay: 0 };
  });
  // Places the new value no longer has (it lost a leading digit): they stay for the roll out, leftmost first.
  const prevChars = [...prev];
  for (let place = chars.length; place < prevChars.length; place++) {
    const char = prevChars[prevChars.length - 1 - place]!;
    const digit = isDigit(char);
    slots.unshift({ key: `${digit ? "d" : "s"}${place}`, char, digit, path: digit ? [Number(char)] : [], dir, delay: 0, leave: true });
  }
  // The carry: changed places in order from the right, each `stagger` after the last, squeezed to fit `spread`.
  const moving = slots.filter((s) => s.path.length > 1 || s.leave).reverse();
  const each = moving.length > 1 ? Math.min(stagger, spread / (moving.length - 1)) : 0;
  moving.forEach((s, rank) => (s.delay = Math.round(rank * each)));
  return slots;
}

/**
 * Delays for `n` items that a change reaches from `origin` outward (a ripple), `step` ms per item of distance, squeezed
 * so the farthest starts at most `spread` ms in. `origin` -1 (nothing changed) gives all zeros.
 */
export function rippleDelays(origin: number, n: number, step = ODOMETER_STAGGER, spread = ODOMETER_SPREAD): number[] {
  if (origin < 0 || n < 1) return Array.from({ length: Math.max(0, n) }, () => 0);
  const far = Math.max(origin, n - 1 - origin);
  const each = far > 0 ? Math.min(step, spread / far) : 0;
  return Array.from({ length: n }, (_, i) => Math.round(Math.abs(i - origin) * each));
}

/**
 * The keyframes for one odometer wheel: a column of `n` digits (path order, read top to bottom when `dir` is 1, reversed
 * when -1) slides from the first digit to the last on a strong ease-out and lands on the baseline with no overshoot (an
 * overshoot on a digit reads as a misaligned baseline, not a bounce). A 2px blur only while it moves fastest, gone by
 * 22% of the turn. Play with `easing: "linear"`: each keyframe carries its own easing.
 */
export function odometerFrames(n: number, dir: 1 | -1): { transform?: string; filter?: string; offset?: number; easing?: string }[] {
  const at = (row: number) => `translateY(${Number(((-row / n) * 100).toFixed(3))}%)`;
  const [from, to] = dir === 1 ? [0, n - 1] : [n - 1, 0];
  return [
    { transform: at(from), filter: "blur(0px)", offset: 0, easing: EASE.out },
    { filter: "blur(2px)", offset: 0.08 },
    { filter: "blur(0px)", offset: 0.22 },
    { transform: at(to), filter: "blur(0px)", offset: 1 },
  ];
}

/**
 * A leaving place rolls out the way the number turns (down for a smaller value) and is fully gone by halfway, so its
 * width can close in the second half without anything showing through. Same ease and blur as a turning digit.
 */
export function odometerLeaveFrames(dir: 1 | -1): { transform?: string; opacity?: number; filter?: string; offset?: number; easing?: string }[] {
  const out = dir === -1 ? "translateY(100%)" : "translateY(-100%)";
  return [
    { transform: "translateY(0)", opacity: 1, filter: "blur(0px)", offset: 0, easing: EASE.out },
    { filter: "blur(2px)", offset: 0.08 },
    { transform: out, opacity: 0, filter: "blur(0px)", offset: 0.5 },
    { transform: out, opacity: 0, filter: "blur(0px)", offset: 1 },
  ];
}

/* ── Release ────────────────────────────────────────────────────────────────────────────────────────────────────────
   Direct manipulation is decided when the hand lets go: by how far it went, or by a shorter distance thrown fast. A
   hand that stopped before letting go threw nothing, so speed only counts from samples of the last 80ms. */

/** Samples older than this before the release do not count toward its speed. */
export const RELEASE_WINDOW = 80;

/**
 * Speed at release in px per ms from pointer samples (oldest first), using only the last {@link RELEASE_WINDOW} ms
 * before `now`. 0 when the pointer stood still that long or there is too little to tell.
 */
export function releaseVelocity(samples: readonly { x: number; t: number }[], now: number, window = RELEASE_WINDOW): number {
  const recent = samples.filter((s) => now - s.t <= window);
  const a = recent[0];
  const b = recent.at(-1);
  if (recent.length < 2 || !a || !b || b.t - a.t <= 0) return 0;
  return (b.x - a.x) / (b.t - a.t);
}

/**
 * Which way a release commits: 1 or -1, or 0 to spring back. Past `threshold` of `size` it commits by distance; a
 * throw at `flickSpeed` px/ms or faster in the same direction commits from `flickMin` of `size`.
 */
export function decideRelease({ offset, velocity, size, threshold = 0.35, flickSpeed = 0.5, flickMin = 0.08 }: { offset: number; velocity: number; size: number; threshold?: number; flickSpeed?: number; flickMin?: number }): -1 | 0 | 1 {
  if (size <= 0 || offset === 0) return 0;
  const dir = offset > 0 ? 1 : -1;
  if (Math.abs(offset) >= size * threshold) return dir;
  if (Math.abs(velocity) >= flickSpeed && Math.sign(velocity) === dir && Math.abs(offset) >= size * flickMin) return dir;
  return 0;
}

/** How long the rest of a throw takes at the release speed, clamped to [min, max] ms so it neither drags nor snaps. */
export function throwDuration(remaining: number, velocity: number, min: number = MOTION.fast, max: number = MOTION.slow): number {
  const v = Math.abs(velocity);
  if (v < 1e-3) return max;
  return Math.round(Math.min(max, Math.max(min, Math.abs(remaining) / v)));
}

/** Resistance past an edge: the drag keeps moving but less and less, never past `limit` px. */
export const rubberBand = (over: number, limit = 48) => limit * Math.tanh(over / limit);

/* ── Indicator and momentum ─────────────────────────────────────────────────────────────────────────────────────────
   An indicator (a tab underline, a segmented thumb) rides the glide spring and stretches a little along its travel
   while it moves fast, so it reads as one thing being pulled, then settles to its exact size. A thrown marker lands
   where its release speed would carry it, decided at the moment of release. */

/** At most this share of its size an indicator stretches while it moves. */
export const STRETCH_MAX = 0.15;

/**
 * Extra length in px for an indicator of `size` px moving at `velocity` px per second: grows with speed, never past
 * {@link STRETCH_MAX} of the size, 0 at rest.
 */
export function stretchFor(velocity: number, size: number, max = STRETCH_MAX, gain = 0.006): number {
  if (size <= 0) return 0;
  return Math.min(size * max, Math.abs(velocity) * gain);
}

/**
 * How far a throw at `velocity` (px per ms) carries once let go, slowing by `rate` each ms (0.995: a short, firm glide).
 * The sum of the geometric decay, so it is the distance at which the motion would stop on its own.
 */
export const projectThrow = (velocity: number, rate = 0.995) => (velocity * rate) / (1 - rate);
