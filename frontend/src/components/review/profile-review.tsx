"use client"

import { ArrowRightIcon, PlusIcon } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { ErrorNotice, Notice } from "@/components/layout/notice"
import { ConflictNotice } from "@/components/review/conflict-notice"
import { ContactForm } from "@/components/review/contact-form"
import { FactGroup } from "@/components/review/fact-group"
import { Button } from "@/components/ui/button"
import { useSessionActions } from "@/hooks/use-session"
import { count } from "@/lib/format"
import {
  emptiedRows,
  findConflicts,
  groupRows,
  hasChanges,
  joinAll,
  keepOnly,
  newEntry,
  newRow,
  toRows,
  toUpdate,
  type EntryKind,
} from "@/lib/profile"
import type { CandidateProfile, Session } from "@/lib/types"

const NEW_ENTRIES: [EntryKind, string][] = [
  ["exp", "Job"],
  ["edu", "Education"],
  ["proj", "Project"],
]

interface ProfileReviewProps {
  session: Session
  /** Given when a finished CV exists: leave without changing anything. */
  onClose?: () => void
}

/** Check and correct every fact before anything is written. */
export function ProfileReview({ session, onClose }: ProfileReviewProps) {
  if (!session.profile) {
    return <Notice tone="rejected" title="This session stopped too early. Please start a new CV." />
  }
  return <ProfileForm session={session} profile={session.profile} onClose={onClose} />
}

/** The form itself. It keeps the edits until they are saved. */
function ProfileForm({ session, profile, onClose }: ProfileReviewProps & { profile: CandidateProfile }) {
  const [contact, setContact] = useState(profile.contact)
  const [rows, setRows] = useState(() => toRows(profile))
  const { save, generate } = useSessionActions(session.id)

  const isDirty = hasChanges(profile, contact, rows)
  const emptied = emptiedRows(rows)
  const groups = groupRows(rows)
  const conflicts = findConflicts(rows)
  const factCount = rows.filter((row) => row.value.trim()).length
  const isBusy = save.isPending || generate.isPending

  /** Save the edits and show what the server made of them (new ids and sources). */
  async function saveEdits() {
    const saved = await save.mutateAsync(toUpdate(contact, rows))
    if (saved.profile) {
      setContact(saved.profile.contact)
      setRows(toRows(saved.profile))
    }
  }

  /** Save if needed, then start the Writer. A failure is shown through the mutations' `error`. */
  async function run(alsoWrite: boolean) {
    try {
      if (isDirty) await saveEdits()
      if (alsoWrite) await generate.mutateAsync()
      else toast.success("Saved")
    } catch {
      // Shown by the ErrorNotice below.
    }
  }

  return (
    <form
      className="space-y-6"
      onSubmit={(event) => {
        event.preventDefault()
        void run(true)
      }}
    >
      <div className="max-w-prose space-y-2">
        <h2 className="text-3xl">Is all of this true?</h2>
        <p className="leading-relaxed text-muted-foreground">
          The CV is written from these facts and nothing else. Correct them, delete them, or add what
          is missing. The label beside each fact shows the words it came from.
        </p>
      </div>
      {onClose && (
        <Notice title="Saving a change removes the finished CV, because it would no longer match your facts. You can write a new one straight away." />
      )}

      <ContactForm contact={contact} onChange={setContact} />
      {conflicts.map((conflict) => (
        <ConflictNotice
          key={`${conflict[0].entry_id} ${conflict[0].type}`}
          entry={groups.find((group) => group.entryId === conflict[0].entry_id)?.title ?? ""}
          conflict={conflict}
          onChoose={(row) => setRows(keepOnly(rows, row))}
          onJoin={() => setRows(joinAll(rows, conflict))}
        />
      ))}
      {groups.map((group) => (
        <FactGroup
          key={group.entryId ?? "general"}
          group={group}
          onAdd={(type, entryId) => setRows([...rows, newRow(type, entryId)])}
          onChange={(key, value) =>
            setRows(rows.map((row) => (row.key === key ? { ...row, value } : row)))
          }
          onRemove={(keys) => setRows(rows.filter((row) => !keys.includes(row.key)))}
        />
      ))}
      <div className="flex flex-wrap items-center gap-2">
        {NEW_ENTRIES.map(([kind, label]) => (
          <Button
            key={kind}
            type="button"
            variant="outline"
            onClick={() => setRows([...rows, ...newEntry(rows, kind)])}
          >
            <PlusIcon /> {label}
          </Button>
        ))}
      </div>

      <div className="sticky bottom-0 space-y-3 border-t bg-background py-4">
        <ErrorNotice error={save.error ?? generate.error} />
        <div className="flex flex-wrap items-center gap-3">
          <p className="mr-auto text-sm text-muted-foreground">
            {emptied.length > 0
              ? `${count(emptied.length, "fact")} left empty: fill in or remove`
              : conflicts.length > 0
                ? `${count(conflicts.length, "question")} above still open`
                : `${count(factCount, "fact")}${isDirty ? ", not saved yet" : ""}`}
          </p>
          {onClose && (
            <Button type="button" variant="ghost" onClick={onClose} disabled={isBusy}>
              Back to the CV
            </Button>
          )}
          <Button
            type="button"
            variant="outline"
            disabled={!isDirty || isBusy || emptied.length > 0}
            onClick={() => void run(false)}
          >
            Save
          </Button>
          <Button type="submit" size="lg" disabled={isBusy || emptied.length > 0 || conflicts.length > 0 || factCount === 0}>
            {isBusy ? "One moment…" : "These are true, write my CV"} <ArrowRightIcon />
          </Button>
        </div>
      </div>
    </form>
  )
}
