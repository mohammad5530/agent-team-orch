"use client";
/** @registry part-of="agent-cli-core" */
/** The marks and character art the looks open with, drawn as SVG cells so they join in any font. */

import { useId, type ReactNode } from "react";
import { cn } from "@/lib/knowns/utils";

const svg = { viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;
// The launch sprite of the claude-like look as a 1-bit grid, one rect per run of lit cells: read quadrant by quadrant
// from the three rows of ▐▛█▜▝▀ characters the CLI prints, so each pixel is a quarter cell.
const SPRITE = ["000111111111111100", "000110111111101100", "011111111111111111", "000111111111111100", "000101000000010100"];
// A terminal cell is taller than wide, so each sprite pixel is stretched to keep its shape.
const SPRITE_PH = 2.4;

/** The claude-like welcome box's default logo: a pixel sprite drawn as a crisp SVG grid. */
export function PixelSprite({ scale = 4, className }: { scale?: number; className?: string }) {
  const w = SPRITE[0]?.length ?? 0;
  const h = SPRITE.length * SPRITE_PH;
  const rects: ReactNode[] = [];
  SPRITE.forEach((row, y) => {
    for (let x = 0; x < w; ) {
      if (row[x] !== "1") {
        x += 1;
        continue;
      }
      let end = x;
      while (end < w && row[end] === "1") end += 1;
      rects.push(<rect key={`${x}-${y}`} x={x} y={y * SPRITE_PH} width={end - x} height={SPRITE_PH} />);
      x = end;
    }
  });
  return (
    <svg aria-hidden width={w * scale} height={h * scale} viewBox={`0 0 ${w} ${h}`} shapeRendering="crispEdges" fill="currentColor" className={cn("block flex-none", className)}>
      {rects}
    </svg>
  );
}

// The grok-like launch mark as a 1-bit grid, read dot by dot from the 14 x 7 braille cells the CLI prints (blank
// rows trimmed): one rounded dot per raised braille dot.
const DOTS = [
  "0000000000000000000000000010",
  "0000000000001111100000000100",
  "0000000001111111111100001000",
  "0000000011111111111100010000",
  "0000000111110000000000110000",
  "0000001111000000000001100000",
  "0000011110000000000011110000",
  "0000011100000000000111110000",
  "0000111000000000001101110000",
  "0000111000000000011000111000",
  "0000111000000000100000111000",
  "0000111000000001000000111000",
  "0000111000000010000000111000",
  "0000111000000000000000111000",
  "0000111000000000000000110000",
  "0000011100000000000001110000",
  "0000011100000000000011110000",
  "0000011100000000000111100000",
  "0000011000000000001111000000",
  "0000110000111111111110000000",
  "0000100001111111111100000000",
  "0001000000011111110000000000",
  "0010000000000000000000000000",
  "0100000000000000000000000000",
];
const DOT_CELL = 10;
const DOT_SIZE = 5.2;

/**
 * The grok-like launch mark: a grid of dots under a grey gradient. With `shimmer` the gradient sweeps across it on a
 * loop; the CSS holds it still under reduced motion.
 */
export function DotMark({ scale = 4, shimmer = false, className }: { scale?: number; shimmer?: boolean; className?: string }) {
  const uid = useId().replace(/[^a-z0-9]/gi, "");
  const cols = DOTS[0]?.length ?? 0;
  const W = cols * DOT_CELL;
  const H = DOTS.length * DOT_CELL;
  const off = (DOT_CELL - DOT_SIZE) / 2;
  const dots: ReactNode[] = [];
  DOTS.forEach((row, y) => {
    for (let x = 0; x < cols; x++) if (row[x] === "1") dots.push(<rect key={`${x}-${y}`} x={x * DOT_CELL + off} y={y * DOT_CELL + off} width={DOT_SIZE} height={DOT_SIZE} rx={0.9} />);
  });
  return (
    <svg aria-hidden width={cols * scale} height={DOTS.length * scale} viewBox={`0 0 ${W} ${H}`} className={cn("block flex-none", className)}>
      <defs>
        <mask id={`m${uid}`}>
          <g fill="#fff">{dots}</g>
        </mask>
        {/* One reflect period is twice the vector, so the sweep below loops without a seam. */}
        <linearGradient id={`g${uid}`} gradientUnits="userSpaceOnUse" x1="0" y1="0" x2={W * 0.42} y2={H * 0.18} spreadMethod="reflect">
          <stop offset="0" stopColor="var(--cli-mark-a)" />
          <stop offset="1" stopColor="var(--cli-mark-b)" />
        </linearGradient>
      </defs>
      <g mask={`url(#m${uid})`}>
        <rect data-cli-shimmer={shimmer ? "" : undefined} x={-W} y={-H} width={W * 3} height={H * 3} fill={`url(#g${uid})`} />
      </g>
    </svg>
  );
}

// The opencode-like wordmark in block letters, two words, four rows of cells. █ ▀ ▄ are full, top and bottom halves;
// "_" is a cell of shadow, "^" a top half over shadow, "~" a top half in shadow.
const WORDMARK = {
  left: ["                   ", "█▀▀█ █▀▀█ █▀▀█ █▀▀▄", "█__█ █__█ █^^^ █__█", "▀▀▀▀ █▀▀▀ ▀▀▀▀ ▀~~▀"],
  right: ["             ▄     ", "█▀▀▀ █▀▀█ █▀▀█ █▀▀█", "█___ █__█ █__█ █^^^", "▀▀▀▀ ▀▀▀▀ ▀▀▀▀ ▀▀▀▀"],
};
type Half = "fg" | "shade" | null;
const HALVES: Record<string, [Half, Half]> = { "█": ["fg", "fg"], "▀": ["fg", null], "▄": [null, "fg"], _: ["shade", "shade"], "^": ["fg", "shade"], "~": ["shade", null] };

/** The opencode-like launch wordmark, drawn cell by cell: the first word muted, the second in the text colour. */
export function BlockWordmark({ scale = 4, className }: { scale?: number; className?: string }) {
  const width = (WORDMARK.left[0]?.length ?? 0) * 2 + 1;
  const rects: ReactNode[] = [];
  (["left", "right"] as const).forEach((side, s) => {
    const tone = s === 0 ? "var(--cli-muted)" : "var(--cli-fg)";
    const shade = `color-mix(in srgb, var(--cli-bg) 75%, ${tone})`;
    WORDMARK[side].forEach((line, y) => {
      Array.from(line).forEach((ch, x) => {
        (HALVES[ch] ?? [null, null]).forEach((h, i) => {
          if (h) rects.push(<rect key={`${s}-${x}-${y}-${i}`} x={s * ((WORDMARK.left[0]?.length ?? 0) + 1) + x} y={y * 2 + i} width={1} height={1} style={{ fill: h === "fg" ? tone : shade }} />);
        });
      });
    });
  });
  return (
    <svg role="img" aria-label="opencode" width={width * scale} height={8 * scale} viewBox={`0 0 ${width} 8`} shapeRendering="crispEdges" className={cn("block h-auto max-w-full flex-none", className)}>
      {rects}
    </svg>
  );
}

// The antigravity-like launch mark as the CLI prints it: ten half-cell rows of ▀ and ▄ in 256-colour steps, an arch
// that runs warm at the top and cool at the feet. A letter is one half cell in that colour, "." is empty.
const AGY_COLORS: Record<string, string> = {
  a: "#d7af5f", b: "#ff8700", c: "#ff5f5f", d: "#ff875f", e: "#afd75f", f: "#87d75f", g: "#afaf5f", h: "#87af5f", i: "#d7875f",
  j: "#d75f5f", k: "#5faf5f", l: "#5faf87", m: "#5f87d7", n: "#5f87af", o: "#8787af", p: "#875fd7", q: "#875faf", r: "#5f5fd7",
  s: "#af5f87", t: "#5fd787", u: "#5fafd7", v: "#5fafaf", w: "#5f87ff", x: "#5fafff", y: "#5fd7af",
};
const AGY_ROWS = [".....bc.....", "....abdc....", "...egidcc...", "...fhidjj...", "..hklnopqs..", "..flm..mrq..", "..tv....mm..", ".tuu....wwm.", ".yx......ww.", "xx........ww"];

/** The antigravity-like launch mark, drawn half cell by half cell from the characters the CLI prints. */
export function AntigravityBlockMark({ scale = 4, className }: { scale?: number; className?: string }) {
  const w = AGY_ROWS[0]?.length ?? 0;
  const rects: ReactNode[] = [];
  AGY_ROWS.forEach((row, y) => {
    Array.from(row).forEach((c, x) => {
      const fill = AGY_COLORS[c];
      if (fill) rects.push(<rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} style={{ fill }} />);
    });
  });
  // A cell is about twice as tall as it is wide, so a half cell is drawn square.
  return (
    <svg aria-hidden width={w * scale} height={AGY_ROWS.length * scale} viewBox={`0 0 ${w} ${AGY_ROWS.length}`} preserveAspectRatio="none" shapeRendering="crispEdges" className={cn("block flex-none", className)}>
      {rects}
    </svg>
  );
}

// The launch screen shows no start commands any more; pass `commands` to list some under the wordmark.
// The pi-like mark as the CLI prints it: two rows of ▀ █ ▄ cells, eight half cells in three colours. Each string is a
// row of half cells, top to bottom; a letter is a half cell in that colour, "." is empty.
const PI_COLORS: Record<string, string> = { c: "#e48a7a", b: "#4f8eb3", a: "#eab65d" };
const PI_ROWS = ["ccc.", "b.c.", "bb.a", "b..a"];

/** The pi-like mark: four cells wide and two lines tall, so it sits beside the version and the keys. */
export function PiBlockMark({ className }: { className?: string }) {
  const rects: ReactNode[] = [];
  PI_ROWS.forEach((row, y) => {
    Array.from(row).forEach((c, x) => {
      const fill = PI_COLORS[c];
      if (fill) rects.push(<rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} style={{ fill }} />);
    });
  });
  return (
    <svg aria-hidden viewBox="0 0 4 4" preserveAspectRatio="none" shapeRendering="crispEdges" className={cn("block h-[3.2em] w-[4ch] flex-none", className)}>
      {rects}
    </svg>
  );
}

// The hermes-like banner and hero, character for character as the CLI prints them (MIT, see THIRD_PARTY_NOTICES.md),
// with the colour of each row as a look token: gold, amber, bronze, then a darker gold.
const HERMES_TONES = { g: "var(--cli-model)", a: "var(--cli-accent)", b: "var(--cli-frame)", d: "var(--cli-muted)" } as const;
type Tone = keyof typeof HERMES_TONES;
const HERMES_WORDMARK: [Tone, string][] = [
  ["g", "██╗  ██╗███████╗██████╗ ███╗   ███╗███████╗███████╗       █████╗  ██████╗ ███████╗███╗   ██╗████████╗"],
  ["g", "██║  ██║██╔════╝██╔══██╗████╗ ████║██╔════╝██╔════╝      ██╔══██╗██╔════╝ ██╔════╝████╗  ██║╚══██╔══╝"],
  ["a", "███████║█████╗  ██████╔╝██╔████╔██║█████╗  ███████╗█████╗███████║██║  ███╗█████╗  ██╔██╗ ██║   ██║"],
  ["a", "██╔══██║██╔══╝  ██╔══██╗██║╚██╔╝██║██╔══╝  ╚════██║╚════╝██╔══██║██║   ██║██╔══╝  ██║╚██╗██║   ██║"],
  ["b", "██║  ██║███████╗██║  ██║██║ ╚═╝ ██║███████╗███████║      ██║  ██║╚██████╔╝███████╗██║ ╚████║   ██║"],
  ["b", "╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝╚═╝     ╚═╝╚══════╝╚══════╝      ╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═══╝   ╚═╝"],
];
const HERMES_HERO: [Tone, string][] = [
  ["b", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣀⡀⠀⣀⣀⠀⢀⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["b", "⠀⠀⠀⠀⠀⠀⢀⣠⣴⣾⣿⣿⣇⠸⣿⣿⠇⣸⣿⣿⣷⣦⣄⡀⠀⠀⠀⠀⠀⠀"],
  ["a", "⠀⢀⣠⣴⣶⠿⠋⣩⡿⣿⡿⠻⣿⡇⢠⡄⢸⣿⠟⢿⣿⢿⣍⠙⠿⣶⣦⣄⡀⠀"],
  ["a", "⠀⠀⠉⠉⠁⠶⠟⠋⠀⠉⠀⢀⣈⣁⡈⢁⣈⣁⡀⠀⠉⠀⠙⠻⠶⠈⠉⠉⠀⠀"],
  ["g", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⣿⡿⠛⢁⡈⠛⢿⣿⣦⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["g", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠿⣿⣦⣤⣈⠁⢠⣴⣿⠿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["a", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠈⠉⠻⢿⣿⣦⡉⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["a", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠘⢷⣦⣈⠛⠃⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["b", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢠⣴⠦⠈⠙⠿⣦⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["b", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠸⣿⣤⡈⠁⢤⣿⠇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["d", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠉⠛⠷⠄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["d", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣀⠑⢶⣄⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["d", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠁⢰⡆⠈⡿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["d", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠈⠳⠈⣡⠞⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
  ["d", "⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀"],
];

// A terminal cell drawn in SVG units: 1 wide, 2 tall, so the strokes of box-drawing letters meet across cells and
// braille rows touch, whatever font the page has. Double lines sit at these offsets inside the cell.
const DL = { x: [0.3, 0.7], y: [0.75, 1.25] } as const;
const BOX: Record<string, string> = {
  "═": `M0 ${DL.y[0]}H1M0 ${DL.y[1]}H1`,
  "║": `M${DL.x[0]} 0V2M${DL.x[1]} 0V2`,
  "╗": `M0 ${DL.y[0]}H${DL.x[1]}V2M0 ${DL.y[1]}H${DL.x[0]}V2`,
  "╔": `M1 ${DL.y[0]}H${DL.x[0]}V2M1 ${DL.y[1]}H${DL.x[1]}V2`,
  "╝": `M0 ${DL.y[1]}H${DL.x[1]}V0M0 ${DL.y[0]}H${DL.x[0]}V0`,
  "╚": `M1 ${DL.y[1]}H${DL.x[0]}V0M1 ${DL.y[0]}H${DL.x[1]}V0`,
};
// Braille dot n (1-8) as its bit and its place in the cell.
const BRAILLE_DOTS: [number, number, number][] = [
  [0x01, 0, 0], [0x02, 0, 1], [0x04, 0, 2], [0x08, 1, 0], [0x10, 1, 1], [0x20, 1, 2], [0x40, 0, 3], [0x80, 1, 3],
];

function CharArt({ rows, label, fit, className }: { rows: [Tone, string][]; label?: string; fit?: boolean; className?: string }) {
  const cols = Math.max(...rows.map(([, r]) => Array.from(r).length));
  const shapes: ReactNode[] = [];
  rows.forEach(([tone, row], y) => {
    const color = HERMES_TONES[tone];
    const cells = Array.from(row);
    // A run of full blocks is one rect, so no seam shows between them.
    for (let x = 0; x < cells.length; ) {
      if (cells[x] !== "█") {
        x += 1;
        continue;
      }
      let end = x;
      while (cells[end] === "█") end += 1;
      shapes.push(<rect key={`r${x}-${y}`} x={x} y={y * 2} width={end - x} height={2.02} fill={color} />);
      x = end;
    }
    cells.forEach((ch, x) => {
      const key = `${x}-${y}`;
      const o = ch.codePointAt(0)! - 0x2800;
      if (ch === "█") return;
      if (BOX[ch]) shapes.push(<path key={key} d={BOX[ch]} transform={`translate(${x} ${y * 2})`} fill="none" stroke={color} strokeWidth={0.14} />);
      else if (o > 0 && o < 256)
        for (const [bit, dx, dy] of BRAILLE_DOTS) if (o & bit) shapes.push(<circle key={`${key}-${bit}`} cx={x + 0.3 + dx * 0.4} cy={y * 2 + 0.25 + dy * 0.5} r={0.17} fill={color} />);
    });
  });
  // One cell is 1ch by 2 units; the art keeps that shape and shrinks to fit when `fit` is on.
  return (
    <svg
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      viewBox={`0 0 ${cols} ${rows.length * 2}`}
      shapeRendering="geometricPrecision"
      style={{ width: fit ? `min(100%, ${cols}ch)` : `${cols}ch` }}
      className={cn("block h-auto max-w-full flex-none select-none", className)}
    >
      {label && <title>{label}</title>}
      {shapes}
    </svg>
  );
}

/** The hermes-like banner: the block wordmark over the panel, in its gold, amber and bronze rows. */
export function HermesWordmark({ className }: { className?: string }) {
  return <CharArt rows={HERMES_WORDMARK} label="Hermes Agent" fit className={className} />;
}

/** The hermes-like hero in the panel: braille, row by row. */
export function HermesHero({ className }: { className?: string }) {
  return <CharArt rows={HERMES_HERO} className={className} />;
}

/** The neutral "who is running" glyph, for any agent without a mark of its own. */
export const TERMINAL_GLYPH = (
  <svg {...svg}>
    <rect x="1.75" y="2.75" width="12.5" height="10.5" rx="2" />
    <path d="m4.75 6.25 2 1.75-2 1.75M8.5 10h2.75" />
  </svg>
);
