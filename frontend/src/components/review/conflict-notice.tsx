"use client"

import { Notice } from "@/components/layout/notice"
import { SourceBadge } from "@/components/review/source-badge"
import { Button } from "@/components/ui/button"
import { FACT_LABELS, type FactRow } from "@/lib/profile"

interface ConflictNoticeProps {
  /** The job or course, as named in the list of facts. */
  entry: string
  /** The rows that disagree: same job, same kind, different values. */
  conflict: FactRow[]
  onChoose: (row: FactRow) => void
  onJoin: () => void
}

/** Ask which value is right. The program must not decide this: it would be a guess. */
export function ConflictNotice({ entry, conflict, onChoose, onJoin }: ConflictNoticeProps) {
  const label = FACT_LABELS[conflict[0].type]
  return (
    <Notice title={`${label}: which is right for ${entry}?`}>
      <p>There is more than one answer. Your CV can be written once you have chosen.</p>
      <ul className="space-y-2 py-2">
        {conflict.map((row) => (
          <li key={row.key} className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 font-medium break-words">{row.value}</span>
            {row.original?.value === row.value && <SourceBadge fact={row.original} />}
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={`Use ${row.value}`}
              onClick={() => onChoose(row)}
            >
              Use this
            </Button>
          </li>
        ))}
      </ul>
      <Button type="button" variant="outline" size="sm" onClick={onJoin}>
        {conflict.length === 2 ? "Both are right" : "All are right"}
      </Button>
    </Notice>
  )
}
