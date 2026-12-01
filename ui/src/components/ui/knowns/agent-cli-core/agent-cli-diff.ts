export interface DiffLine {
  type: "context" | "add" | "del";
  text: string;
  /** 1-based line numbers in the old and new file, on the sides the line is on. */
  oldNo?: number;
  newNo?: number;
  /** The changed span [start, end) of a line that replaces another. */
  marks?: [number, number][];
}

const linesOf = (s: string) => (s === "" ? [] : s.replace(/\r\n/g, "\n").replace(/\n$/, "").split("\n"));

/** Above this many cells the table is skipped: everything old goes, everything new comes. An edit in a CLI is small. */
const MAX_CELLS = 4_000_000;

/** Every line of `before` and `after`, kept, removed or added, from a longest common subsequence. */
export function diffLines(before: string, after: string): DiffLine[] {
  const a = linesOf(before);
  const b = linesOf(after);
  // Trim the shared head and tail first: most edits touch a few lines in the middle.
  let head = 0;
  while (head < a.length && head < b.length && a[head] === b[head]) head++;
  let tail = 0;
  while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail++;
  const am = a.slice(head, a.length - tail);
  const bm = b.slice(head, b.length - tail);
  const ops: DiffLine["type"][] = [];
  if (am.length * bm.length > MAX_CELLS) {
    ops.push(...am.map(() => "del" as const), ...bm.map(() => "add" as const));
  } else {
    // lcs[i][j]: the longest common run of am[i..] and bm[j..].
    const w = bm.length + 1;
    const lcs = new Uint32Array((am.length + 1) * w);
    for (let i = am.length - 1; i >= 0; i--)
      for (let j = bm.length - 1; j >= 0; j--) lcs[i * w + j] = am[i] === bm[j] ? (lcs[(i + 1) * w + j + 1] ?? 0) + 1 : Math.max(lcs[(i + 1) * w + j] ?? 0, lcs[i * w + j + 1] ?? 0);
    let i = 0;
    let j = 0;
    // On a tie the removal goes first, so a changed line reads old, then new.
    while (i < am.length || j < bm.length) {
      if (i < am.length && j < bm.length && am[i] === bm[j]) {
        ops.push("context");
        i++;
        j++;
      } else if (j < bm.length && (i === am.length || (lcs[i * w + j + 1] ?? 0) > (lcs[(i + 1) * w + j] ?? 0))) {
        ops.push("add");
        j++;
      } else {
        ops.push("del");
        i++;
      }
    }
  }
  const out: DiffLine[] = [];
  let o = 0;
  let n = 0;
  const keep = (k: number) => {
    for (let x = 0; x < k; x++) out.push({ type: "context", text: a[o] ?? "", oldNo: ++o, newNo: ++n });
  };
  keep(head);
  for (const op of ops) {
    if (op === "context") keep(1);
    else if (op === "del") out.push({ type: "del", text: a[o] ?? "", oldNo: ++o });
    else out.push({ type: "add", text: b[n] ?? "", newNo: ++n });
  }
  keep(tail);
  return out;
}

/** Only the changed lines and `context` lines around them. */
export function trimContext(lines: DiffLine[], context = 3): DiffLine[] {
  const near = new Uint8Array(lines.length);
  lines.forEach((l, i) => {
    if (l.type === "context") return;
    for (let k = Math.max(0, i - context); k <= Math.min(lines.length - 1, i + context); k++) near[k] = 1;
  });
  return lines.filter((_, i) => near[i]);
}

/** The lines of a unified patch (the @@ headers set the numbers; file headers are skipped). */
export function patchLines(patch: string): DiffLine[] {
  const out: DiffLine[] = [];
  let o = 0;
  let n = 0;
  let inHunk = false;
  for (const raw of linesOf(patch)) {
    const at = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw);
    if (at) {
      o = Number(at[1]) - 1;
      n = Number(at[2]) - 1;
      inHunk = true;
      continue;
    }
    if (!inHunk || raw.startsWith("\\")) continue;
    const text = raw.slice(1);
    if (raw[0] === "+") out.push({ type: "add", text, newNo: ++n });
    else if (raw[0] === "-") out.push({ type: "del", text, oldNo: ++o });
    else if (raw[0] === " " || raw === "") out.push({ type: "context", text, oldNo: ++o, newNo: ++n });
    else inHunk = false;
  }
  return out;
}

/** Where a removed line and the line that replaces it differ: the span between their shared start and end. */
export function withMarks(lines: DiffLine[]): DiffLine[] {
  const out = lines.map((l) => ({ ...l }));
  for (let i = 0; i < out.length; ) {
    if (out[i]?.type !== "del") {
      i++;
      continue;
    }
    let d = i;
    while (out[d]?.type === "del") d++;
    let e = d;
    while (out[e]?.type === "add") e++;
    // Pair a run of removals with the additions right after it, line by line.
    for (let k = 0; k < Math.min(d - i, e - d); k++) {
      const del = out[i + k];
      const add = out[d + k];
      if (!del || !add) continue;
      const x = del.text;
      const y = add.text;
      let s = 0;
      while (s < x.length && s < y.length && x[s] === y[s]) s++;
      let t = 0;
      while (t < x.length - s && t < y.length - s && x[x.length - 1 - t] === y[y.length - 1 - t]) t++;
      // A line rewritten end to end is not worth marking.
      if (s + t === 0) continue;
      if (x.length - t > s) del.marks = [[s, x.length - t]];
      if (y.length - t > s) add.marks = [[s, y.length - t]];
    }
    i = e;
  }
  return out;
}

export function countChanges(lines: DiffLine[]): { added: number; removed: number } {
  let added = 0;
  let removed = 0;
  for (const l of lines) {
    if (l.type === "add") added++;
    else if (l.type === "del") removed++;
  }
  return { added, removed };
}

/** The lines to print for an edit, from before and after or a patch. */
export function editLines(src: { before?: string; after?: string; patch?: string }, context = 3): DiffLine[] {
  const lines = src.patch ? patchLines(src.patch) : trimContext(diffLines(src.before ?? "", src.after ?? ""), context);
  return withMarks(lines);
}
