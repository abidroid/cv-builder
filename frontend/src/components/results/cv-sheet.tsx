import { Fragment, type ReactNode } from "react"

import { ProofLine } from "@/components/results/proof-line"
import { provenLines, summaryLines } from "@/lib/proof"
import type { CVDocument, SectionName, Session, TemplateName } from "@/lib/types"
import { cn } from "@/lib/utils"

/** The colours of `app/rendering/templates.py`. */
export const ACCENTS: Record<TemplateName, string> = { classic: "#1F3A5F", modern: "#0F766E" }

/** The white sheet that the CV and the letter lie on. */
export const PAPER =
  "rounded-sm bg-white px-6 py-8 font-[Calibri,Carlito,sans-serif] text-[0.98rem] leading-snug break-words text-neutral-900 shadow-xl ring-1 shadow-black/10 ring-black/10 sm:px-14 sm:py-12"

interface CVSheetProps {
  session: Session
  cv: CVDocument
  template: TemplateName
}

/**
 * The finished CV on a white sheet, in the same order as the PDF.
 *
 * It stays white in dark mode: it stands for paper. Lines worded by the Writer
 * can be clicked; names, titles and dates are copied from the facts by code.
 */
export function CVSheet({ session, cv, template }: CVSheetProps) {
  const isModern = template === "modern"
  const accent = { color: ACCENTS[template] }
  const lines = provenLines(session)
  const byText = new Map(lines.map((line) => [line.claim.text, line]))
  const proof = (text: string) => <ProofLine text={text} line={byText.get(text)} />

  const bullets = (texts: string[]) =>
    texts.length > 0 && (
      <ul className="mt-1 list-disc space-y-1 pl-5">
        {texts.map((text, index) => (
          <li key={index}>{proof(text)}</li>
        ))}
      </ul>
    )
  const entry = (header: string[], texts: string[], key: number) => {
    const [first, ...rest] = header.filter(Boolean)
    return (
      <div key={key} className="mt-2.5 first:mt-0">
        <p>
          <strong>{first}</strong>
          {rest.map((part) => ` | ${part}`).join("")}
        </p>
        {bullets(texts)}
      </div>
    )
  }
  const summary = summaryLines(lines, cv.summary)

  const sections: Record<SectionName, ReactNode> = {
    summary: cv.summary && (
      <p>
        {summary.length > 0
          ? summary.map((line, index) => (
              <Fragment key={line.claim.id}>
                {index > 0 && " "}
                <ProofLine text={line.claim.text} line={line} />
              </Fragment>
            ))
          : cv.summary}
      </p>
    ),
    experience:
      cv.experience.length > 0 &&
      cv.experience.map((job, i) => entry([job.title, job.employer, job.dates], job.bullets, i)),
    projects: bullets(cv.projects),
    education:
      cv.education.length > 0 &&
      cv.education.map((c, i) => entry([c.degree, c.institution, c.dates], c.details, i)),
    skills: cv.skills.length > 0 && (
      <p>
        {cv.skills.map((skill, index) => (
          <Fragment key={index}>
            {index > 0 && ", "}
            {proof(skill)}
          </Fragment>
        ))}
      </p>
    ),
    certifications: cv.certifications.length > 0 && <p>{cv.certifications.join(", ")}</p>,
    languages: cv.languages.length > 0 && <p>{cv.languages.join(", ")}</p>,
  }

  const { contact } = cv
  const details = [contact.location, contact.phone, contact.email, ...contact.links].filter(Boolean)
  return (
    <article className={PAPER}>
      {contact.full_name && (
        <p className={cn("font-bold", isModern ? "text-4xl" : "text-3xl")} style={accent}>
          {contact.full_name}
        </p>
      )}
      {details.length > 0 && <p className="mt-1 text-sm">{details.join(" | ")}</p>}
      {cv.section_order.map(
        (name) =>
          sections[name] && (
            <section key={name} className={isModern ? "mt-6" : "mt-5"}>
              <h3
                // As a style: `cn` would take a font-family class for a font weight and drop it.
                style={{ ...accent, fontFamily: "inherit" }}
                className={cn(
                  "mb-1.5 pb-0.5 text-lg font-bold tracking-normal capitalize",
                  isModern && "border-b border-current",
                )}
              >
                {name}
              </h3>
              {sections[name]}
            </section>
          ),
      )}
    </article>
  )
}
