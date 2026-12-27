import { Fragment } from "react"

import { diffRows, diffWords, type DiffRow, type Piece } from "@/lib/diff"
import { provenLines, summaryLines } from "@/lib/proof"
import type { CVDocument, Session } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Path B: the uploaded CV on the left, the new one on the right, changed words marked. */
export function SideBySide({ session, cv }: { session: Session; cv: CVDocument }) {
  const summary = summaryLines(provenLines(session), cv.summary).map((line) => line.claim.text)
  const rows = diffRows(session.change_log, cv, summary)
  return (
    <div className="overflow-hidden rounded-2xl border bg-card">
      <div className="hidden grid-cols-2 border-b text-sm font-medium sm:grid">
        <p className="px-5 py-3">Uploaded CV</p>
        <p className="border-l px-5 py-3">This CV</p>
      </div>
      {rows.map((row, index) => (
        <Fragment key={index}>
          {row.section !== rows[index - 1]?.section && (
            <h4 className="border-b bg-muted/50 px-5 py-2 text-sm font-medium capitalize">{row.section}</h4>
          )}
          <Row row={row} />
        </Fragment>
      ))}
    </div>
  )
}

/** One line in both versions. On a phone the two stand below each other. */
function Row({ row }: { row: DiffRow }) {
  const isSame = row.kind === "same"
  const { before, after } = diffWords(row.before, row.after)
  return (
    <div className="grid border-b leading-relaxed break-words last:border-b-0 sm:grid-cols-2">
      <div className={cn("min-w-0 px-5 pt-3 sm:pb-3", isSame && "hidden text-muted-foreground sm:block")}>
        {row.before ? (
          <p>
            <span className="sr-only">Before: </span>
            <Marked pieces={before} className="bg-rejected-soft line-through decoration-rejected/60" />
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">Not in the uploaded CV as a line</p>
        )}
      </div>
      <div className={cn("min-w-0 px-5 pt-1 pb-3 sm:border-l sm:pt-3", isSame && "pt-3 text-muted-foreground")}>
        {row.after ? (
          <p>
            <span className="sr-only">After: </span>
            <Marked pieces={after} className="bg-verified-soft" />
          </p>
        ) : (
          <p className="text-sm font-medium">Left out</p>
        )}
        {row.reason && <p className="mt-1 text-sm text-muted-foreground">Why: {row.reason}</p>}
      </div>
    </div>
  )
}

/** A line with its changed words highlighted. */
function Marked({ pieces, className }: { pieces: Piece[]; className: string }) {
  return pieces.map((piece, index) => (
    <Fragment key={index}>
      {index > 0 && " "}
      {piece.isChanged ? (
        <mark className={cn("rounded-sm px-0.5 text-inherit", className)}>{piece.text}</mark>
      ) : (
        piece.text
      )}
    </Fragment>
  ))
}
