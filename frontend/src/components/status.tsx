import {
  ArrowRightLeftIcon,
  CheckIcon,
  CircleDashedIcon,
  TriangleAlertIcon,
  XIcon,
  type LucideIcon,
} from "lucide-react"

import { cn } from "@/lib/utils"
import type { Fit, GapStatus, Verdict } from "@/lib/types"

type Tone = "verified" | "caution" | "rejected"

const TONES: Record<Tone, string> = {
  verified: "bg-verified-soft text-verified",
  caution: "bg-caution-soft text-caution",
  rejected: "bg-rejected-soft text-rejected",
}

/** A small label with a colour, an icon and a word, so colour never carries the meaning alone. */
function StatusBadge({ tone, icon: Icon, label }: { tone: Tone; icon: LucideIcon; label: string }) {
  return (
    <span
      className={cn(
        "inline-flex w-fit shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium",
        TONES[tone],
      )}
    >
      <Icon className="size-3.5" strokeWidth={2.5} />
      {label}
    </span>
  )
}

/** The Fact-Checker's decision on one line. */
export function VerdictBadge({ verdict }: { verdict: Verdict["verdict"] }) {
  if (verdict === "supported") return <StatusBadge tone="verified" icon={CheckIcon} label="Supported" />
  if (verdict === "overstated")
    return <StatusBadge tone="caution" icon={TriangleAlertIcon} label="Overstated" />
  return <StatusBadge tone="rejected" icon={XIcon} label="Unsupported" />
}

/** The Analyst's overall verdict on CV and job. */
export function FitBadge({ fit }: { fit: Fit }) {
  if (fit === "strong") return <StatusBadge tone="verified" icon={CheckIcon} label="Strong match" />
  if (fit === "partial")
    return <StatusBadge tone="caution" icon={CircleDashedIcon} label="Partial match" />
  return <StatusBadge tone="rejected" icon={XIcon} label="Weak match" />
}

/** How well the CV covers one requirement. */
export function GapBadge({ status }: { status: GapStatus }) {
  if (status === "matched") return <StatusBadge tone="verified" icon={CheckIcon} label="Matched" />
  if (status === "transferable")
    return <StatusBadge tone="caution" icon={ArrowRightLeftIcon} label="Transferable" />
  return <StatusBadge tone="rejected" icon={XIcon} label="Missing" />
}
