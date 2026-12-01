import type { ReactNode } from "react";

export type GraphObjectKind = "issue" | "doc" | "decision";

const S = { viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;

/** An open issue: a ring with a dot. */
export const IssueGlyph = () => (
  <svg {...S}>
    <circle cx="8" cy="8" r="5.75" />
    <circle cx="8" cy="8" r="1.25" fill="currentColor" stroke="none" />
  </svg>
);

/** A doc: a page with a folded corner and two lines. */
export const DocGlyph = () => (
  <svg {...S}>
    <path d="M9.25 1.75h-4.5a1 1 0 0 0-1 1v10.5a1 1 0 0 0 1 1h6.5a1 1 0 0 0 1-1V4.75l-3-3z" />
    <path d="M9.25 1.75v3h3M6 8.5h4M6 11h2.75" />
  </svg>
);

/** A decision: a diamond with a check. */
export const DecisionGlyph = () => (
  <svg {...S}>
    <path d="M8 1.75 14.25 8 8 14.25 1.75 8 8 1.75z" />
    <path d="m5.75 8.1 1.6 1.6 2.9-3.1" />
  </svg>
);

export const OBJECT_KIND_LABEL: Record<GraphObjectKind, string> = { issue: "Issue", doc: "Doc", decision: "Decision" };

/** The built-in glyph for a kind; a kind without one gets the doc glyph. */
export function objectGlyph(kind: GraphObjectKind | undefined): ReactNode {
  return kind === "issue" ? <IssueGlyph /> : kind === "decision" ? <DecisionGlyph /> : <DocGlyph />;
}
