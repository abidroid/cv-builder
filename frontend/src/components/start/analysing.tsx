"use client"

import { LoaderCircleIcon } from "lucide-react"
import { useEffect, useState } from "react"

import type { Path } from "@/lib/types"

const WORK: Record<Path, string[]> = {
  A: [
    "Check the text for hidden instructions to an AI",
    "List what the job requires, most important first",
    "Prepare questions for you",
  ],
  B: [
    "Check both documents for hidden instructions to an AI",
    "List what the job requires and read your CV, at the same time",
    "Compare the two and score your CV as it is now",
    "Prepare questions about the gaps",
  ],
}

/**
 * What the user sees while the start request waits.
 *
 * The server answers only at the end, so we show the time and the list of work,
 * not a progress bar: its position would be a guess.
 */
export function Analysing({ path }: { path: Path }) {
  const [elapsed, setElapsed] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setElapsed((value) => value + 1), 1_000)
    return () => clearInterval(timer)
  }, [])

  return (
    <div role="status" className="mx-auto flex w-full max-w-lg flex-1 flex-col justify-center gap-8 px-4 py-16">
      <LoaderCircleIcon className="size-8 animate-spin text-primary" strokeWidth={1.6} />
      <div className="space-y-2">
        <h1 className="text-4xl">Reading your {path === "A" ? "job description" : "documents"}</h1>
        <p className="text-muted-foreground">
          Usually 5 to 60 seconds; a scanned CV takes longer. Please keep this page open.
        </p>
      </div>
      <ul className="space-y-3 border-l-2 pl-5 text-sm">
        {WORK[path].map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ul>
      <p aria-hidden className="font-mono text-sm text-muted-foreground tabular-nums">
        {elapsed} s
      </p>
    </div>
  )
}
