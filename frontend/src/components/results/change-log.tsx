import type { Change } from "@/lib/types"

const KINDS: Record<Change["kind"], string> = {
  reworded: "Reworded",
  added: "Added",
  removed: "Left out",
}

/** Path B: every difference from the uploaded CV, and why. */
export function ChangeLog({ changes }: { changes: Change[] }) {
  if (changes.length === 0) return <p>Nothing was changed.</p>
  return (
    <ul className="divide-y rounded-2xl border bg-card">
      {changes.map((change, index) => (
        <li key={index} className="grid gap-x-6 gap-y-2 px-5 py-4 sm:grid-cols-[7rem_1fr]">
          <div>
            <p className="text-sm font-medium">{KINDS[change.kind]}</p>
            <p className="text-sm text-muted-foreground capitalize">{change.section}</p>
          </div>
          <div className="min-w-0 space-y-1.5 leading-relaxed break-words">
            {change.before && (
              <p className="text-muted-foreground line-through decoration-muted-foreground/50">
                <span className="sr-only">Before: </span>
                {change.before}
              </p>
            )}
            {change.after && (
              <p>
                <span className="sr-only">After: </span>
                {change.after}
              </p>
            )}
            <p className="text-sm text-muted-foreground">Why: {change.reason}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}
