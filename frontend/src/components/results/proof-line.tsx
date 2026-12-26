"use client"

import { Quote } from "@/components/review/source-badge"
import { VerdictBadge } from "@/components/status"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import type { ProvenLine } from "@/lib/proof"

/** A line of the CV; a click shows the facts it rests on. Plain text if there is no link. */
export function ProofLine({ text, line }: { text: string; line: ProvenLine | undefined }) {
  if (!line) return text
  return (
    <Popover>
      <PopoverTrigger asChild>
        {/* Not a <button>: a browser never breaks one over two lines like normal text. */}
        <span
          role="button"
          tabIndex={0}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault()
              event.currentTarget.click()
            }
          }}
          className="cursor-pointer rounded-sm decoration-emerald-600 decoration-dotted underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-emerald-600 data-[state=open]:bg-emerald-100"
        >
          {text}
        </span>
      </PopoverTrigger>
      <PopoverContent align="start" className="max-h-96 w-88 max-w-[calc(100vw-2rem)] gap-3 overflow-y-auto p-4">
        {line.verdict && <VerdictBadge verdict={line.verdict.verdict} />}
        {line.facts.map((fact) => (
          <Quote key={fact.id} fact={fact} />
        ))}
      </PopoverContent>
    </Popover>
  )
}
