"use client"

import { FileTextIcon, MessagesSquareIcon, PencilIcon } from "lucide-react"

import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { sourceLabel } from "@/lib/proof"
import type { Fact } from "@/lib/types"

const ICONS = { cv_section: FileTextIcon, interview: MessagesSquareIcon, profile_review: PencilIcon }
const NAMES = { cv_section: "CV", interview: "Interview", profile_review: "Review" }

/** Where a fact came from; a click shows the exact words. */
export function SourceBadge({ fact }: { fact: Fact }) {
  const Icon = ICONS[fact.source]
  return (
    <Popover>
      <PopoverTrigger className="inline-flex h-7 shrink-0 items-center gap-1 rounded-full bg-secondary px-2.5 text-xs font-medium text-secondary-foreground outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50">
        <Icon className="size-3" /> {NAMES[fact.source]}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-4">
        <Quote fact={fact} />
      </PopoverContent>
    </Popover>
  )
}

/** The user's exact words with their source. */
export function Quote({ fact }: { fact: Fact }) {
  return (
    <blockquote className="border-l-2 border-verified pl-3 text-sm leading-relaxed break-words">
      “{fact.quote}”
      <footer className="mt-0.5 text-xs text-muted-foreground">{sourceLabel(fact)}</footer>
    </blockquote>
  )
}
