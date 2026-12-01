/** @registry part-of="agent-cli-antigravity" */

import { cn } from "@/lib/knowns/utils";
import { modelIcon } from "@/lib/knowns/icons/model-icons";

/** An icon mark for the antigravity-like header's logo slot. The header itself defaults to AntigravityBlockMark. */
export function AntigravityMark({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cn("grid size-12 place-items-center [&>*]:size-full [&_svg]:size-full", className)}>
      {modelIcon("antigravity")}
    </span>
  );
}
