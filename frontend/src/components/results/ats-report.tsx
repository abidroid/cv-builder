import { CheckIcon, XIcon } from "lucide-react"

import type { AtsPart, AtsReport as Report } from "@/lib/types"
import { cn } from "@/lib/utils"

const PARTS: [AtsPart, string][] = [
  ["must_have", "Required keywords"],
  ["nice_to_have", "Nice-to-have keywords"],
  ["sections", "Standard sections"],
  ["format", "Length and format"],
]

/** The ATS score: where every point was earned or lost, and before/after for path B. */
export function AtsReport({ before, after }: { before: Report | null; after: Report }) {
  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-end gap-x-10 gap-y-4">
        {before && <Score label="Uploaded CV" score={before.score} className="text-muted-foreground" />}
        <Score label={before ? "This CV" : "ATS score"} score={after.score} />
        <p className="max-w-sm text-sm leading-relaxed text-muted-foreground">
          Calculated by code, not by a model: the same CV always gets the same score. A keyword you
          do not have stays missing, because we do not add it for points.
        </p>
      </div>

      <section className="space-y-5">
        <h3 className="text-xl">Where the points come from</h3>
        {PARTS.map(([part, label]) => (
          <div key={part} className="grid items-center gap-x-6 gap-y-1.5 sm:grid-cols-[12rem_1fr]">
            <p className="text-sm font-medium">{label}</p>
            <div className="space-y-1.5">
              {before && (
                <Meter
                  label={`${label}, uploaded CV`}
                  value={before.points[part]}
                  max={before.max_points[part]}
                  isContext
                />
              )}
              <Meter label={label} value={after.points[part]} max={after.max_points[part]} />
            </div>
          </div>
        ))}
        {before && (
          <p className="flex gap-5 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-4 rounded-full bg-muted-foreground/60" /> Uploaded CV
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-4 rounded-full bg-primary" /> This CV
            </span>
          </p>
        )}
      </section>

      <div className="grid gap-8 sm:grid-cols-2">
        <Keywords title="Found on this CV" words={after.matched} isFound />
        <div className="space-y-8">
          <Keywords title="Required, not found" words={after.missing_must_have} />
          <Keywords title="Nice to have, not found" words={after.missing_nice_to_have} />
        </div>
      </div>
      {after.notes.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {after.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** One big number out of 100. */
function Score({ label, score, className }: { label: string; score: number; className?: string }) {
  return (
    <div className={className}>
      <p className="text-sm">{label}</p>
      <p className="font-heading text-6xl leading-none">
        {Math.round(score)}
        <span className="text-xl text-muted-foreground"> / 100</span>
      </p>
    </div>
  )
}

interface MeterProps {
  label: string
  value: number
  max: number
  /** Grey instead of green: only there to compare with. */
  isContext?: boolean
}

/** A bar for points earned out of points possible, with the numbers beside it. */
function Meter({ label, value, max, isContext = false }: MeterProps) {
  return (
    <div className="flex items-center gap-4">
      <div
        role="meter"
        aria-label={label}
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={max}
        className={cn(
          "h-2 flex-1 overflow-hidden rounded-full",
          isContext ? "bg-muted" : "bg-verified-soft",
        )}
      >
        <div
          className={cn("h-full rounded-full", isContext ? "bg-muted-foreground/60" : "bg-primary")}
          style={{ width: `${max > 0 ? (value / max) * 100 : 0}%` }}
        />
      </div>
      <span
        className={cn("w-20 text-right text-sm tabular-nums", isContext && "text-muted-foreground")}
      >
        {Math.round(value * 10) / 10} of {max}
      </span>
    </div>
  )
}

/** A list of keywords that were found or not. */
function Keywords({ title, words, isFound = false }: { title: string; words: string[]; isFound?: boolean }) {
  if (words.length === 0) return null
  const Icon = isFound ? CheckIcon : XIcon
  return (
    <section className="space-y-3">
      <h3 className="text-xl">{title}</h3>
      <ul className="flex flex-wrap gap-2">
        {words.map((word) => (
          <li key={word} className="flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm">
            <Icon className={cn("size-3.5", isFound ? "text-verified" : "text-rejected")} strokeWidth={2.5} />
            {word}
          </li>
        ))}
      </ul>
    </section>
  )
}
