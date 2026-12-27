"use client"

import { DownloadIcon, LoaderCircleIcon } from "lucide-react"
import { Fragment } from "react"
import { toast } from "sonner"

import { Notice } from "@/components/layout/notice"
import { Rejected } from "@/components/results/fact-check"
import { ProofLine } from "@/components/results/proof-line"
import { ACCENTS, PAPER } from "@/components/results/cv-sheet"
import { Button } from "@/components/ui/button"
import { useSessionActions } from "@/hooks/use-session"
import { errorMessage } from "@/lib/api"
import { letterLines, type ProvenLine } from "@/lib/proof"
import type { CoverLetter as Letter, FileFormat, Session, TemplateName } from "@/lib/types"

interface CoverLetterProps {
  session: Session
  template: TemplateName
  isDownloading: boolean
  onDownload: (format: FileFormat) => void
}

/** The cover letter: ask for it, wait, then read it with the proof of every sentence. */
export function CoverLetter({ session, template, isDownloading, onDownload }: CoverLetterProps) {
  const { writeLetter } = useSessionActions(session.id)
  const { letter } = session
  const write = () => writeLetter.mutate(undefined, { onError: (error) => toast.error(errorMessage(error)) })

  if (letter?.status === "writing") {
    return (
      <p role="status" className="flex items-center gap-3 py-8 text-muted-foreground">
        <LoaderCircleIcon className="size-5 animate-spin" />
        Writing the letter and checking every sentence. This takes about half a minute.
      </p>
    )
  }
  if (!letter?.document) {
    return (
      <div className="space-y-5">
        {letter && (
          <Notice tone="rejected" title="The letter was not finished.">
            <p>Your CV is not affected. Please try again.</p>
          </Notice>
        )}
        <p className="max-w-prose leading-relaxed text-muted-foreground">
          A short letter for the same job, written from the same confirmed facts as your CV. The
          Fact-Checker checks every sentence about you.
        </p>
        <Button disabled={writeLetter.isPending} onClick={write}>
          Write a cover letter
        </Button>
      </div>
    )
  }
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted-foreground">Click a sentence to see the words of yours that prove it.</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" disabled={writeLetter.isPending} onClick={write}>
            Write again
          </Button>
          <Button variant="outline" disabled={isDownloading} onClick={() => onDownload("docx")}>
            <DownloadIcon /> Letter, Word
          </Button>
          <Button disabled={isDownloading} onClick={() => onDownload("pdf")}>
            <DownloadIcon /> Letter, PDF
          </Button>
        </div>
      </div>
      <LetterSheet letter={letter.document} lines={letterLines(session)} accent={ACCENTS[template]} />
      {letter.rejected_claims.length > 0 && (
        <section className="space-y-4">
          <h3 className="text-xl">Stopped by the Fact-Checker</h3>
          <ul className="divide-y rounded-2xl border bg-card">
            {letter.rejected_claims.map((item, index) => (
              <Rejected key={index} item={item} place="letter" />
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

/** The letter on paper, with the same text as the files. */
function LetterSheet({ letter, lines, accent }: { letter: Letter; lines: ProvenLine[]; accent: string }) {
  const byId = new Map(lines.map((line) => [line.claim.id, line]))
  const { contact } = letter
  const details = [contact.location, contact.phone, contact.email, ...contact.links].filter(Boolean)
  return (
    <article className={PAPER}>
      {contact.full_name && (
        <p className="text-3xl font-bold" style={{ color: accent }}>
          {contact.full_name}
        </p>
      )}
      {details.length > 0 && <p className="mt-1 text-sm">{details.join(" | ")}</p>}
      <div className="mt-6 space-y-4">
        <p>{letter.greeting}</p>
        <p>{letter.opening}</p>
        {letter.body.map((sentences, index) => (
          <p key={index}>
            {sentences.map((claim, position) => (
              <Fragment key={claim.id}>
                {position > 0 && " "}
                <ProofLine text={claim.text} line={byId.get(claim.id)} />
              </Fragment>
            ))}
          </p>
        ))}
        <p>{letter.closing}</p>
        <p>
          {letter.sign_off}
          <br />
          {contact.full_name}
        </p>
      </div>
    </article>
  )
}
