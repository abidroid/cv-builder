/** Editing the profile: from the API's facts to form rows and back. */
import type {
  CandidateProfile,
  ContactInfo,
  Fact,
  FactType,
  ProfileUpdate,
} from "@/lib/types"

/** A fact in the form. New rows have no `original` yet. */
export interface FactRow {
  /** Stable React key; new rows have no id from the server. */
  key: string
  type: FactType
  value: string
  entry_id: string | null
  original?: Fact
}

export type EntryKind = "exp" | "edu" | "proj"

/** All rows of one job, course or project, or the general ones (`entryId` null). */
export interface FactGroup {
  entryId: string | null
  kind: EntryKind | "general"
  title: string
  rows: FactRow[]
}

export const FACT_LABELS: Record<FactType, string> = {
  employer: "Employer",
  title: "Job title",
  date: "Dates",
  degree: "Degree",
  institution: "Institution",
  certification: "Certification",
  skill: "Skill",
  tool: "Tool",
  metric: "Number",
  achievement: "What you did",
  language: "Language",
}

const KIND_LABELS = { exp: "Job", edu: "Education", proj: "Project" } as const

/** The fields a new entry starts with. */
const NEW_ENTRY: Record<EntryKind, FactType[]> = {
  exp: ["title", "employer", "date", "achievement"],
  edu: ["degree", "institution", "date"],
  proj: ["achievement"],
}

/** Turn the saved facts into form rows. */
export function toRows(profile: CandidateProfile): FactRow[] {
  return profile.facts.map((fact) => ({
    key: fact.id,
    type: fact.type,
    value: fact.value,
    entry_id: fact.entry_id,
    original: fact,
  }))
}

/** Tell the kind of entry from its id, with the same rule as the backend's `section_of`. */
export function entryKind(entryId: string): EntryKind {
  if (entryId.startsWith("edu")) return "edu"
  return entryId.startsWith("proj") ? "proj" : "exp"
}

/** Sort the rows into one group per job, course and project; general facts come last. */
export function groupRows(rows: FactRow[]): FactGroup[] {
  const ids = [...new Set(rows.flatMap((row) => row.entry_id ?? []))]
  const groups: FactGroup[] = ids.map((entryId) => {
    const own = rows.filter((row) => row.entry_id === entryId)
    const valueOf = (...types: FactType[]) =>
      own.find((row) => types.includes(row.type) && row.value.trim())?.value
    const kind = entryKind(entryId)
    const names = [valueOf("title", "degree"), valueOf("employer", "institution")]
    return {
      entryId,
      kind,
      title: names.filter(Boolean).join(" · ") || `${KIND_LABELS[kind]} without a name`,
      rows: own,
    }
  })
  const order = ["exp", "proj", "edu"]
  groups.sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind))
  const general = rows.filter((row) => row.entry_id === null)
  return [
    ...groups,
    { entryId: null, kind: "general", title: "Skills and everything else", rows: general },
  ]
}

/** Create an empty row. */
export function newRow(type: FactType, entryId: string | null): FactRow {
  return { key: crypto.randomUUID(), type, value: "", entry_id: entryId }
}

/** Create the rows of a new job, course or project, with the next free number. */
export function newEntry(rows: FactRow[], kind: EntryKind): FactRow[] {
  const numbers = rows
    .filter((row) => row.entry_id?.startsWith(kind))
    .map((row) => Number(row.entry_id!.slice(kind.length)) || 0)
  const entryId = `${kind}${Math.max(0, ...numbers) + 1}`
  return NEW_ENTRY[kind].map((type) => newRow(type, entryId))
}

/**
 * Build the body of the PUT request.
 *
 * Source and quote are not sent: only the server may say where a fact came from.
 * A new row that was left empty is not a fact and is skipped.
 */
export function toUpdate(contact: ContactInfo, rows: FactRow[]): ProfileUpdate {
  const clean = (text: string | null) => text?.trim() || null
  return {
    contact: {
      full_name: clean(contact.full_name),
      email: clean(contact.email),
      phone: clean(contact.phone),
      location: clean(contact.location),
      links: contact.links.map((link) => link.trim()).filter(Boolean),
    },
    facts: rows
      .filter((row) => row.value.trim() || row.original)
      .map((row) => ({
        ...(row.original && { id: row.original.id }),
        type: row.type,
        // Untouched text is sent exactly as it came, or it would count as edited.
        value: row.value === row.original?.value ? row.value : row.value.trim(),
        entry_id: row.entry_id,
      })),
  }
}

/** Saved facts whose text was emptied: ambiguous, so the user must fill or delete them. */
export function emptiedRows(rows: FactRow[]): FactRow[] {
  return rows.filter((row) => row.original && !row.value.trim())
}

/** Whether the form differs from the saved profile. */
export function hasChanges(profile: CandidateProfile, contact: ContactInfo, rows: FactRow[]) {
  const saved = toUpdate(profile.contact, toRows(profile))
  return JSON.stringify(saved) !== JSON.stringify(toUpdate(contact, rows))
}
