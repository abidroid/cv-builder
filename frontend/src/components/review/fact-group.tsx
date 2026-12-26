"use client"

import { PlusIcon, Trash2Icon } from "lucide-react"

import { SourceBadge } from "@/components/review/source-badge"
import { Button } from "@/components/ui/button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { FACT_LABELS, type FactGroup as Group, type FactRow } from "@/lib/profile"
import type { FactType } from "@/lib/types"

/** The kinds of fact that make sense in each kind of group. */
const TYPES: Record<Group["kind"], FactType[]> = {
  exp: ["achievement", "metric", "tool", "skill", "title", "employer", "date"],
  proj: ["achievement", "metric", "tool", "skill", "date"],
  edu: ["achievement", "degree", "institution", "date"],
  general: ["skill", "tool", "language", "certification", "achievement", "degree"],
}

interface FactGroupProps {
  group: Group
  onAdd: (type: FactType, entryId: string | null) => void
  onChange: (key: string, value: string) => void
  onRemove: (keys: string[]) => void
}

/** One job, course or project with its facts, all editable. */
export function FactGroup({ group, onAdd, onChange, onRemove }: FactGroupProps) {
  return (
    <section className="rounded-2xl border bg-card">
      <div className="flex items-center gap-3 border-b px-5 py-3">
        <h3 className="min-w-0 flex-1 text-xl break-words">{group.title}</h3>
        {group.entryId && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="text-muted-foreground hover:text-rejected"
            aria-label={`Remove ${group.title}`}
            onClick={() => onRemove(group.rows.map((row) => row.key))}
          >
            <Trash2Icon /> Remove
          </Button>
        )}
      </div>
      <ul className="divide-y px-5">
        {group.rows.map((row) => (
          <Row key={row.key} row={row} onChange={onChange} onRemove={onRemove} />
        ))}
      </ul>
      <div className="px-5 py-3">
        {/* The value stays empty, so the same kind can be added twice in a row. */}
        <Select value="" onValueChange={(type) => onAdd(type as FactType, group.entryId)}>
          <SelectTrigger aria-label={`Add to ${group.title}`} className="border-dashed">
            <PlusIcon className="size-4" />
            <SelectValue placeholder="Add a fact" />
          </SelectTrigger>
          <SelectContent>
            {TYPES[group.kind].map((type) => (
              <SelectItem key={type} value={type}>
                {FACT_LABELS[type]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </section>
  )
}

/** One fact: kind, text, source and delete. */
function Row({ row, onChange, onRemove }: { row: FactRow } & Pick<FactGroupProps, "onChange" | "onRemove">) {
  const label = FACT_LABELS[row.type]
  const isUnchanged = row.original?.value === row.value
  const isEmptied = row.original !== undefined && !row.value.trim()
  return (
    <li className="grid grid-cols-[1fr_auto_auto] items-center gap-x-2 gap-y-1 py-2 sm:grid-cols-[7.5rem_1fr_5.5rem_auto]">
      <span className="text-xs text-muted-foreground max-sm:col-span-3 sm:text-sm">{label}</span>
      <Textarea
        aria-label={label}
        aria-invalid={isEmptied}
        rows={1}
        maxLength={2_000}
        className="min-h-9 resize-none border-transparent bg-transparent py-1.5 hover:border-input dark:bg-transparent"
        placeholder={row.type === "date" ? "Mar 2021 - Present" : label}
        value={row.value}
        onChange={(event) => onChange(row.key, event.target.value)}
      />
      <span className="justify-self-end">
        {row.original && isUnchanged ? (
          <SourceBadge fact={row.original} />
        ) : (
          <span className="text-xs text-muted-foreground">{row.original ? "Edited" : "New"}</span>
        )}
      </span>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        className="text-muted-foreground hover:text-rejected"
        aria-label={`Remove ${label}: ${row.value}`}
        onClick={() => onRemove([row.key])}
      >
        <Trash2Icon />
      </Button>
    </li>
  )
}
