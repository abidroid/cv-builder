"use client"

import {
  ClipboardListIcon,
  CogIcon,
  MessagesSquareIcon,
  PenLineIcon,
  ScaleIcon,
  ShieldIcon,
  type LucideIcon,
} from "lucide-react"

import { VerdictBadge } from "@/components/status"
import { count, seconds } from "@/lib/format"
import type { Activity } from "@/lib/types"

const ICONS: Record<string, LucideIcon> = {
  Analyst: ClipboardListIcon,
  Interviewer: MessagesSquareIcon,
  Writer: PenLineIcon,
  "Fact-Checker": ScaleIcon,
  Guardrails: ShieldIcon,
}

/** What every agent did, in order, with its decision and its cost. */
export function ActivityPanel({ activity }: { activity: Activity[] }) {
  const tokens = activity.reduce((sum, line) => sum + line.tokens_in + line.tokens_out, 0)
  const time = activity.reduce((sum, line) => sum + line.latency_ms, 0)
  return (
    <div className="space-y-5">
      <p className="text-xs text-muted-foreground tabular-nums">
        {count(activity.length, "step")}, {tokens.toLocaleString("en")} tokens, {seconds(time)} of
        model time
      </p>
      <ol aria-label="Agent activity">
        {activity.map((line) => (
          <ActivityLine key={line.seq} line={line} />
        ))}
      </ol>
    </div>
  )
}

/** One step of one agent. */
function ActivityLine({ line }: { line: Activity }) {
  const Icon = ICONS[line.agent] ?? CogIcon
  return (
    <li className="group relative flex gap-3 pb-6 last:pb-0">
      {/* The line that connects the steps; not below the last one. */}
      <span className="absolute top-8 bottom-1 left-3.5 w-px bg-border group-last:hidden" />
      <span className="grid size-7 shrink-0 place-items-center rounded-full border bg-card">
        <Icon className="size-3.5 text-muted-foreground" />
      </span>
      <div className="min-w-0 flex-1 space-y-1 pt-0.5">
        <p className="text-sm">
          <span className="font-medium">{line.agent}</span>{" "}
          <span className="text-muted-foreground">{line.step}</span>
        </p>
        <p className="text-sm break-words">{line.decision}</p>
        {line.verdicts && line.verdicts.length > 0 && <Verdicts verdicts={line.verdicts} />}
        {line.model && (
          <p className="font-mono text-[0.7rem] leading-relaxed text-muted-foreground">
            {line.model} · {line.prompt_version}
            <br />
            {line.tokens_in.toLocaleString("en")} in, {line.tokens_out.toLocaleString("en")} out,{" "}
            {seconds(line.latency_ms)}
          </p>
        )}
      </div>
    </li>
  )
}

/** Every verdict of one check, rejected ones first. */
function Verdicts({ verdicts }: { verdicts: NonNullable<Activity["verdicts"]> }) {
  const rejected = verdicts.filter((verdict) => verdict.verdict !== "supported")
  const supported = verdicts.filter((verdict) => verdict.verdict === "supported")
  return (
    <details className="text-sm" open={rejected.length > 0}>
      <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
        {count(verdicts.length, "verdict")}
      </summary>
      <ul className="mt-2 space-y-1.5">
        {[...rejected, ...supported].map((verdict) => (
          <li key={verdict.claim_id} className="flex items-center gap-2 text-xs">
            <span className="w-8 font-mono text-muted-foreground">{verdict.claim_id}</span>
            <VerdictBadge verdict={verdict.verdict} />
            <span className="text-muted-foreground">
              {verdict.layer === "rules" ? "by code" : "by the model"}
            </span>
          </li>
        ))}
      </ul>
    </details>
  )
}
