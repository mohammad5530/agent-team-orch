import type { GraphNode, NodeState } from "./api";

export const SUMMARY_THRESHOLD = 150;
export const NO_SPEC = "No spec change";
export const areaOf = (spec?: string | null) => (spec ?? "").split("-", 1)[0];
export const waitsForLead = (n: GraphNode) => n.state === "review" || (n.state === "ready" && n.agent === "lead");

export function taskCounts(nodes: GraphNode[]) {
  const states: Partial<Record<NodeState, number>> = {};
  let lead = 0;
  for (const n of nodes) {
    states[n.state] = (states[n.state] ?? 0) + 1;
    if (waitsForLead(n)) lead++;
  }
  return { states, lead, total: nodes.length, complete: (states.done ?? 0) + (states.skipped ?? 0) };
}

export interface LayoutNode {
  id: string;
  deps: string[];
  created?: number;
  stub?: "before" | "after";
}

export interface GraphGroup extends LayoutNode {
  counts: ReturnType<typeof taskCounts>;
}

export function groupTasks(nodes: GraphNode[], byArea: boolean): GraphGroup[] {
  const key = (n: GraphNode) => byArea ? areaOf(n.spec) : (n.spec ?? "");
  const byId = new Map(nodes.map((n) => [n.id, key(n)]));
  const groups = new Map<string, { tasks: GraphNode[]; deps: Set<string> }>();
  for (const n of nodes) {
    const id = key(n);
    if (!groups.has(id)) groups.set(id, { tasks: [], deps: new Set() });
    const group = groups.get(id)!;
    group.tasks.push(n);
    for (const d of n.deps) {
      const other = byId.get(d);
      if (other !== undefined && other !== id) group.deps.add(other);
    }
  }
  return [...groups].map(([id, group]) => ({ id, deps: [...group.deps], counts: taskCounts(group.tasks) }));
}

export function indexTasks(nodes: GraphNode[]) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const users = new Map<string, string[]>(nodes.map((n) => [n.id, []]));
  for (const n of nodes) for (const d of n.deps) users.get(d)?.push(n.id);
  return { byId, users };
}

export function related({ byId, users }: ReturnType<typeof indexTasks>, id: string, steps = Infinity) {
  const out = new Set([id]);
  // Traverse each direction independently, so an ancestor's other branches are excluded.
  for (const neighbors of [(x: string) => byId.get(x)?.deps, (x: string) => users.get(x)]) {
    const visited = new Set([id]);
    const queue: [string, number][] = [[id, 0]];
    for (let i = 0; i < queue.length; i++) {
      const [current, distance] = queue[i];
      if (distance >= steps) continue;
      for (const next of neighbors(current) ?? []) {
        if (!byId.has(next) || visited.has(next)) continue;
        visited.add(next);
        out.add(next);
        queue.push([next, distance + 1]);
      }
    }
  }
  return out;
}

export interface TaskTile extends LayoutNode {
  task: GraphNode;
}

export function changeTiles(tasks: GraphNode[], byId: Map<string, GraphNode>, users: Map<string, string[]>): TaskTile[] {
  const local = new Set(tasks.map((n) => n.id));
  const stubs = new Map<string, TaskTile>();
  const addStub = (task: GraphNode, stub: NonNullable<LayoutNode["stub"]>) => {
    const id = stub + ":" + task.id;
    if (!stubs.has(id)) stubs.set(id, { id, task, stub, deps: [], created: task.created });
    return stubs.get(id)!;
  };
  const tiles = tasks.map((task) => {
    const deps = task.deps.flatMap((d) => {
      if (local.has(d)) return [d];
      const other = byId.get(d);
      return other && other.spec !== task.spec ? [addStub(other, "before").id] : [];
    });
    for (const u of users.get(task.id) ?? []) {
      const other = byId.get(u);
      if (other && other.spec !== task.spec) addStub(other, "after").deps.push(task.id);
    }
    return { id: task.id, task, deps, created: task.created };
  });
  return [...tiles, ...stubs.values()];
}

export interface Placed<T> {
  node: T;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Laid<T> {
  placed: Map<string, Placed<T>>;
  edges: { from: string; to: string }[];
  width: number;
  height: number;
}

const PAD = 28;
const GAP_X = 72;
const GAP_Y = 18;

/** Grouping tasks can create cycles. Assign each strongly connected component one column. */
function columns(deps: Map<string, string[]>, users: Map<string, string[]>) {
  const order: string[] = [];
  const seen = new Set<string>();
  for (const root of deps.keys()) {
    if (seen.has(root)) continue;
    const stack = [{ id: root, next: 0 }];
    seen.add(root);
    while (stack.length) {
      const top = stack[stack.length - 1];
      const links = users.get(top.id)!;
      if (top.next === links.length) {
        order.push(top.id);
        stack.pop();
        continue;
      }
      const next = links[top.next++];
      if (seen.has(next)) continue;
      seen.add(next);
      stack.push({ id: next, next: 0 });
    }
  }
  const rank = new Map<string, number>();
  const assigned = new Set<string>();
  for (const root of order.reverse()) {
    if (assigned.has(root)) continue;
    const component = [root];
    assigned.add(root);
    let col = 0;
    for (let i = 0; i < component.length; i++) {
      for (const parent of deps.get(component[i])!) {
        const earlier = rank.get(parent);
        if (earlier !== undefined) col = Math.max(col, earlier + 1);
        if (assigned.has(parent)) continue;
        assigned.add(parent);
        component.push(parent);
      }
    }
    for (const id of component) rank.set(id, col);
  }
  return rank;
}

export function layout<T extends LayoutNode>(
  nodes: T[], width: number, height: number,
  { rowsPerColumn = Infinity, gapX = GAP_X, gapY = GAP_Y } = {},
): Laid<T> {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const deps = new Map(nodes.map((n) => [n.id, n.deps.filter((d) => byId.has(d))]));
  const users = new Map(nodes.map((n) => [n.id, [] as string[]]));
  for (const [id, parents] of deps) for (const parent of parents) users.get(parent)!.push(id);

  const main = nodes.filter((n) => !n.stub);
  const ranks = columns(new Map(main.map((n) => [n.id, deps.get(n.id)!.filter((d) => !byId.get(d)!.stub)])),
    new Map(main.map((n) => [n.id, users.get(n.id)!.filter((u) => !byId.get(u)!.stub)])));
  const left = nodes.filter((n) => n.stub === "before").map((n) => n.id);
  const right = nodes.filter((n) => n.stub === "after").map((n) => n.id);
  const cols: string[][] = [];
  for (const n of main.sort((a, b) => (a.created ?? 0) - (b.created ?? 0) || a.id.localeCompare(b.id))) {
    (cols[ranks.get(n.id)!] ??= []).push(n.id);
  }
  if (left.length) cols.unshift(left);
  if (right.length) cols.push(right);

  // Reduce crossings by ordering each column by the positions of its neighbours.
  const row = new Map<string, number>();
  const index = (col: string[]) => col.forEach((id, i) => row.set(id, i));
  cols.forEach(index);
  const mean = (ids: string[], fallback: number) => ids.length ? ids.reduce((s, id) => s + row.get(id)!, 0) / ids.length : fallback;
  const sweep = (i: number, neighbors: Map<string, string[]>) => {
    const positions = new Map(cols[i].map((id) => [id, mean(neighbors.get(id)!, row.get(id)!)]));
    cols[i].sort((a, b) => positions.get(a)! - positions.get(b)!);
    index(cols[i]);
  };
  for (let pass = 0; pass < 4; pass++) {
    for (let i = 1; i < cols.length; i++) sweep(i, deps);
    for (let i = cols.length - 2; i >= 0; i--) sweep(i, users);
  }

  // Give dense overview columns a readable height. Each rank still stays before the next.
  const display = cols.flatMap((col) => {
    const chunks: string[][] = [];
    for (let start = 0; start < col.length; start += rowsPerColumn) chunks.push(col.slice(start, start + rowsPerColumn));
    return chunks;
  });
  const size = display.map((col) => byId.get(col[0])!.stub ? { w: 176, h: 40 } : { w: width, h: height });
  const heights = display.map((col, i) => col.length * (size[i].h + gapY) - gapY);
  const tallest = Math.max(height, ...heights);
  const placed = new Map<string, Placed<T>>();
  let x = PAD;
  display.forEach((col, i) => {
    const { w, h } = size[i];
    col.forEach((id, j) => placed.set(id, { node: byId.get(id)!, x, y: PAD + j * (h + gapY), w, h }));
    x += w + gapX;
  });
  const edges = nodes.flatMap((n) => deps.get(n.id)!.map((d) => ({ from: d, to: n.id })));
  return { placed, edges, width: x + PAD - (display.length ? gapX : 0), height: tallest + PAD * 2 };
}
