import { CheckIcon } from "lucide-react"

import type { Stage } from "@/lib/types"
import { cn } from "@/lib/utils"

const STEPS = ["Analyse", "Interview", "Review", "Write and check", "CV"]
const POSITION: Record<Stage, number> = {
  analysing: 0,
  interviewing: 1,
  review: 2,
  failed: 2,
  generating: 3,
  done: 4,
}

/** Show the five steps and where the session is now. */
export function StageStepper({ stage }: { stage: Stage }) {
  const current = POSITION[stage]
  return (
    <ol className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
      {STEPS.map((step, index) => {
        const isDone = index < current || stage === "done"
        const isCurrent = index === current
        return (
          <li
            key={step}
            aria-current={isCurrent ? "step" : undefined}
            className={cn(
              "flex items-center gap-1.5 text-muted-foreground",
              isCurrent && "font-medium text-foreground",
              // On a phone only the current step is shown in words.
              !isCurrent && "max-sm:hidden",
            )}
          >
            {isDone ? (
              <CheckIcon className="size-4 text-verified" strokeWidth={2.5} />
            ) : (
              <span
                className={cn(
                  "mx-1 size-2 rounded-full border border-muted-foreground",
                  isCurrent && "border-primary bg-primary",
                )}
              />
            )}
            {step}
          </li>
        )
      })}
    </ol>
  )
}
