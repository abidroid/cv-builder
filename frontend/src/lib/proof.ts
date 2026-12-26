/** Linking a line of the CV to the facts and the verdict behind it. */
import type { Claim, Fact, Session, Verdict } from "@/lib/types"

/** One approved line with everything that proves it. */
export interface ProvenLine {
  claim: Claim
  facts: Fact[]
  verdict: Verdict | undefined
}

/** Join every line of the finished CV with its facts and its last verdict. */
export function provenLines(session: Session): ProvenLine[] {
  const facts = new Map(session.profile?.facts.map((fact) => [fact.id, fact]))
  const verdicts = new Map(session.fact_check?.verdicts.map((v) => [v.claim_id, v]))
  return session.claims.map((claim) => ({
    claim,
    facts: claim.fact_ids.flatMap((id) => facts.get(id) ?? []),
    verdict: verdicts.get(claim.id),
  }))
}

/** Say in words where a fact came from. */
export function sourceLabel(fact: Fact): string {
  if (fact.source === "cv_section") return `Your CV, ${fact.source_ref}`
  if (fact.source === "interview") return `Interview, question ${fact.source_ref.replace(/^q/, "")}`
  return "You, at the review"
}

/**
 * Find the sentences of the summary.
 *
 * The document holds the summary as one text. The claims start with its
 * sentences, so we take claims until they add up to that text.
 */
export function summaryLines(lines: ProvenLine[], summary: string): ProvenLine[] {
  const found: ProvenLine[] = []
  let text = ""
  for (const line of lines) {
    if (text === summary) break
    text = text ? `${text} ${line.claim.text}` : line.claim.text
    found.push(line)
  }
  return text === summary ? found : []
}
