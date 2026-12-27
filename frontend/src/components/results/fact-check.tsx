import { Quote } from "@/components/review/source-badge"
import { VerdictBadge } from "@/components/status"
import { count } from "@/lib/format"
import { provenLines } from "@/lib/proof"
import type { RejectedClaim, Session } from "@/lib/types"

/** Every verdict: first the lines that were stopped, then the approved ones with their proof. */
export function FactCheck({ session }: { session: Session }) {
  const lines = provenLines(session)
  const rejected = session.rejected_claims
  return (
    <div className="space-y-10">
      <section className="space-y-4">
        <h3 className="text-xl">Stopped by the Fact-Checker</h3>
        {rejected.length === 0 ? (
          <p className="text-muted-foreground">Nothing this time: every line passed the first check.</p>
        ) : (
          <ul className="divide-y rounded-2xl border bg-card">
            {rejected.map((item, index) => (
              <Rejected key={index} item={item} place="CV" />
            ))}
          </ul>
        )}
      </section>
      <section className="space-y-4">
        <h3 className="text-xl">On your CV: {count(lines.length, "line")}, each with its proof</h3>
        <ul className="divide-y rounded-2xl border bg-card">
          {lines.map(({ claim, facts, verdict }) => (
            <li key={claim.id}>
              <details className="px-5 py-3.5">
                <summary className="flex cursor-pointer list-none items-start gap-4 [&::-webkit-details-marker]:hidden">
                  <span className="min-w-0 flex-1 leading-relaxed">{claim.text}</span>
                  {verdict && <VerdictBadge verdict={verdict.verdict} />}
                </summary>
                <div className="mt-3 space-y-3">
                  {facts.map((fact) => (
                    <Quote key={fact.id} fact={fact} />
                  ))}
                  {verdict?.reason && <p className="text-sm text-muted-foreground">{verdict.reason}</p>}
                </div>
              </details>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

/** A line that failed: its wording, the reason, and what happened to it. */
export function Rejected({ item, place }: { item: RejectedClaim; place: "CV" | "letter" }) {
  const checker = item.verdict.layer === "rules" ? "by code" : "by the model"
  const outcome = item.action === "dropped" ? `Left out of the ${place}.` : "Sent back to the Writer."
  return (
    <li className="space-y-2 px-5 py-4">
      <div className="flex items-start gap-4">
        <p className="min-w-0 flex-1 leading-relaxed text-muted-foreground line-through decoration-rejected/60">
          {item.claim.text}
        </p>
        <VerdictBadge verdict={item.verdict.verdict} />
      </div>
      <p className="text-sm">{item.verdict.reason}</p>
      <p className="text-sm text-muted-foreground">
        Draft {item.draft}, found {checker}. {outcome}
      </p>
    </li>
  )
}
