/**
 * The shapes the API sends and accepts.
 *
 * Written by hand after the backend's `app/schemas/`; when a schema changes
 * there, change it here too.
 */

export type Path = "A" | "B"
export type Stage = "analysing" | "interviewing" | "review" | "generating" | "done" | "failed"
export type TemplateName = "classic" | "modern"
export type FileFormat = "pdf" | "docx"
export type Fit = "strong" | "partial" | "weak"

export interface User {
  id: string
  email: string
  full_name: string
  created_at: string
}

// ---------- Job and gap analysis ----------

export interface Requirement {
  id: string
  text: string
  keywords: string[]
}

export interface JobProfile {
  role: string
  seniority: "intern" | "junior" | "mid" | "senior" | "lead" | "unspecified"
  must_have: Requirement[]
  nice_to_have: Requirement[]
  keywords: string[]
}

export type GapStatus = "matched" | "transferable" | "missing"

export interface GapItem {
  requirement_id: string
  status: GapStatus
  fact_ids: string[]
  /** The candidate may well have it: the Interviewer asks about it. */
  plausible: boolean
  reason: string
}

export interface GapReport {
  items: GapItem[]
  assessment: { fit: Fit; reason: string }
}

// ---------- Interview ----------

export interface Question {
  id: string
  slot_id: string
  text: string
  kind: "opening" | "follow_up" | "related"
  /** Shown above the question, e.g. after an off-topic message. */
  notice: string
}

export interface Exchange {
  question: Question
  answer: string
}

// ---------- Profile ----------

export type FactType =
  | "employer"
  | "title"
  | "date"
  | "degree"
  | "institution"
  | "certification"
  | "skill"
  | "tool"
  | "metric"
  | "achievement"
  | "language"

export type FactSource = "cv_section" | "interview" | "profile_review"

/** One thing the candidate stated, with the proof of where they stated it. */
export interface Fact {
  id: string
  type: FactType
  value: string
  /** The job (exp1), course (edu1) or project (proj1) it belongs to. */
  entry_id: string | null
  source: FactSource
  source_ref: string
  quote: string
}

export interface ContactInfo {
  full_name: string | null
  email: string | null
  phone: string | null
  location: string | null
  links: string[]
}

export interface CandidateProfile {
  contact: ContactInfo
  facts: Fact[]
}

/** Body of PUT /sessions/{id}/profile. The server sets source and quote itself. */
export interface ProfileUpdate {
  contact: ContactInfo
  facts: { id?: string; type: FactType; value: string; entry_id: string | null }[]
}

// ---------- CV and its reports ----------

export type SectionName =
  | "summary"
  | "experience"
  | "projects"
  | "education"
  | "skills"
  | "certifications"
  | "languages"

export interface CVDocument {
  contact: ContactInfo
  summary: string
  experience: { employer: string; title: string; dates: string; bullets: string[] }[]
  projects: string[]
  education: { degree: string; institution: string; dates: string; details: string[] }[]
  skills: string[]
  certifications: string[]
  languages: string[]
  section_order: SectionName[]
}

/** One line of the CV and the facts that prove it. */
export interface Claim {
  id: string
  text: string
  fact_ids: string[]
  change_reason: string
}

export interface Verdict {
  claim_id: string
  verdict: "supported" | "unsupported" | "overstated"
  reason: string
  /** `rules` is plain code, `llm` is the Fact-Checker model. */
  layer: "rules" | "llm"
}

export interface RejectedClaim {
  draft: number
  claim: Claim
  verdict: Verdict
  action: "rewritten" | "dropped"
}

export type AtsPart = "must_have" | "nice_to_have" | "sections" | "format"

export interface AtsReport {
  score: number
  points: Record<AtsPart, number>
  max_points: Record<AtsPart, number>
  matched: string[]
  missing_must_have: string[]
  missing_nice_to_have: string[]
  notes: string[]
}

export interface Change {
  kind: "reworded" | "added" | "removed"
  section: "summary" | "experience" | "projects" | "education" | "skills"
  before: string
  after: string
  reason: string
}

// ---------- Cover letter ----------

export interface CoverLetter {
  contact: ContactInfo
  greeting: string
  opening: string
  /** Paragraphs of sentences. Only these come from the model; code wrote the rest. */
  body: Claim[][]
  closing: string
  sign_off: string
}

export interface LetterState {
  status: "writing" | "done" | "failed"
  document: CoverLetter | null
  fact_check: { verdicts: Verdict[] } | null
  rejected_claims: RejectedClaim[]
}

// ---------- Session ----------

export interface Activity {
  seq: number
  agent: string
  step: string
  decision: string
  verdicts: Pick<Verdict, "claim_id" | "verdict" | "layer">[] | null
  model: string | null
  prompt_version: string | null
  tokens_in: number
  tokens_out: number
  latency_ms: number
  created_at: string
}

export interface SessionSummary {
  id: string
  path: Path
  stage: Stage
  role: string
  fit: Fit | null
  ats_before: number | null
  ats_after: number | null
  created_at: string
  expires_at: string
}

export interface Session {
  id: string
  path: Path
  stage: Stage
  created_at: string
  expires_at: string
  removed_lines: string[]
  unreadable_pages: number[]
  job: JobProfile | null
  gap_report: GapReport | null
  question: Question | null
  questions_asked: number
  max_questions: number
  history: Exchange[]
  profile: CandidateProfile | null
  original_cv: CVDocument | null
  ats_before: AtsReport | null
  cv: CVDocument | null
  claims: Claim[]
  ats_after: AtsReport | null
  change_log: Change[]
  fact_check: { verdicts: Verdict[] } | null
  rejected_claims: RejectedClaim[]
  /** Null until the user asks for one. */
  letter: LetterState | null
  activity: Activity[]
}
