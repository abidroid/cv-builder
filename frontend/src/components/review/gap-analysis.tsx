import { ChevronDownIcon } from "lucide-react"

import { GapBadge } from "@/components/status"
import type { GapItem, GapStatus, Requirement, Session } from "@/lib/types"

const ORDER: GapStatus[] = ["matched", "transferable", "missing"]

/** Path B: which requirements the uploaded CV covers, and an honest overall verdict. */
export function GapAnalysis({ session, defaultOpen = false }: { session: Session; defaultOpen?: boolean }) {
  const { gap_report: report, job } = session
  if (!report || !job) return null
  const items = new Map(report.items.map((item) => [item.requirement_id, item]))
  const totals = ORDER.map((status) => {
    const total = report.items.filter((item) => item.status === status).length
    return `${total} ${status}`
  })
  return (
    <details open={defaultOpen} className="group rounded-2xl border bg-card">
      <summary className="flex cursor-pointer list-none items-center gap-4 px-5 py-4 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">
          <span className="block font-heading text-xl">Your uploaded CV against this job</span>
          <span className="text-sm text-muted-foreground">{totals.join(", ")}</span>
        </span>
        <ChevronDownIcon className="size-5 text-muted-foreground transition-transform group-open:rotate-180" />
      </summary>
      <div className="space-y-6 border-t px-5 py-5">
        <p className="max-w-prose leading-relaxed">{report.assessment.reason}</p>
        <RequirementList title="Required" requirements={job.must_have} items={items} />
        <RequirementList title="Nice to have" requirements={job.nice_to_have} items={items} />
      </div>
    </details>
  )
}

interface RequirementListProps {
  title: string
  requirements: Requirement[]
  items: Map<string, GapItem>
}

/** One group of requirements with the status and the reason for each. */
function RequirementList({ title, requirements, items }: RequirementListProps) {
  if (requirements.length === 0) return null
  return (
    <section className="space-y-1">
      <h3 className="text-lg">{title}</h3>
      <ul className="divide-y">
        {requirements.map((requirement) => {
          const item = items.get(requirement.id)
          return (
            <li key={requirement.id} className="flex flex-wrap items-start gap-x-4 gap-y-1 py-3 sm:flex-nowrap">
              <span className="w-32 shrink-0">{item && <GapBadge status={item.status} />}</span>
              <div className="min-w-0 space-y-0.5">
                <p className="font-medium">{requirement.text}</p>
                <p className="text-sm text-muted-foreground">
                  {item?.reason}
                  {item?.plausible && " The interview asks about this."}
                </p>
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
