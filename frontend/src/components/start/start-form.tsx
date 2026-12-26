"use client"

import { useMutation, useQueryClient } from "@tanstack/react-query"
import { ArrowRightIcon, FileTextIcon, MessagesSquareIcon } from "lucide-react"
import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"

import { ErrorNotice } from "@/components/layout/notice"
import { Analysing } from "@/components/start/analysing"
import { FilePicker } from "@/components/start/file-picker"
import { isJobReady, JobInput, type JobSource } from "@/components/start/job-input"
import { Button } from "@/components/ui/button"
import { startSession } from "@/lib/api"
import { sessionUrl } from "@/lib/session"
import type { Path } from "@/lib/types"
import { cn } from "@/lib/utils"

const PATHS = [
  { path: "A", icon: MessagesSquareIcon, title: "Build from scratch", text: "Through an interview" },
  { path: "B", icon: FileTextIcon, title: "Tailor my CV", text: "From a CV you upload" },
] as const

/** Pack the input the way the API expects it: exactly one job description, a CV for path B only. */
function toForm(path: Path, job: JobSource, cv: File | null): FormData {
  const form = new FormData()
  form.set("path", path)
  if (job.kind === "text") form.set("jd_text", job.text)
  if (job.kind === "url") form.set("jd_url", job.url.trim())
  if (job.kind === "file" && job.file) form.set("jd_file", job.file)
  if (path === "B" && cv) form.set("cv_file", cv)
  return form
}

/** Choose a path, give the job description and (path B) the CV, and start. */
export function StartForm() {
  const wanted = useSearchParams().get("path")
  const [path, setPath] = useState<Path>(wanted === "B" ? "B" : "A")
  const [job, setJob] = useState<JobSource>({ kind: "text", text: "", file: null, url: "" })
  const [cv, setCv] = useState<File | null>(null)
  const router = useRouter()
  const queryClient = useQueryClient()

  const start = useMutation({
    mutationFn: () => startSession(toForm(path, job, cv)),
    onSuccess: (session) => {
      queryClient.setQueryData(["session", session.id], session)
      router.push(sessionUrl(session.id))
    },
  })

  // Also after success, until the next page has opened.
  if (start.isPending || start.isSuccess) return <Analysing path={path} />

  const isReady = isJobReady(job) && (path === "A" || cv !== null)
  return (
    <form
      className="mx-auto w-full max-w-3xl space-y-10 px-4 py-12 sm:px-6"
      onSubmit={(event) => {
        event.preventDefault()
        start.mutate()
      }}
    >
      <h1 className="text-4xl">Which job is this CV for?</h1>
      {/* At the top, because that is where the page opens again after a refusal. */}
      <ErrorNotice error={start.error} title="This did not work, and nothing was saved." />

      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="sr-only">How do you want to start?</legend>
        {PATHS.map(({ path: option, icon: Icon, title, text }) => (
          <label
            key={option}
            className={cn(
              "flex cursor-pointer items-center gap-4 rounded-xl border bg-card p-4 transition-colors focus-within:ring-3 focus-within:ring-ring/50",
              path === option ? "border-primary ring-1 ring-primary" : "hover:border-foreground/30",
            )}
          >
            <input
              type="radio"
              name="path"
              className="sr-only"
              checked={path === option}
              onChange={() => setPath(option)}
            />
            <Icon className="size-5 text-muted-foreground" />
            <span>
              <span className="block font-medium">{title}</span>
              <span className="text-sm text-muted-foreground">{text}</span>
            </span>
          </label>
        ))}
      </fieldset>

      <section className="space-y-3">
        <h2 className="text-2xl">Job description</h2>
        <JobInput value={job} onChange={setJob} />
      </section>

      {path === "B" && (
        <section className="space-y-3">
          <h2 className="text-2xl">Your current CV</h2>
          <FilePicker label="Choose your CV" file={cv} onChange={setCv} />
          <p className="text-xs text-muted-foreground">
            The file is read and then discarded. Your facts are deleted after 7 days, or when you say so.
          </p>
        </section>
      )}

      <Button type="submit" size="lg" disabled={!isReady}>
        {path === "A" ? "Start the interview" : "Compare my CV with the job"} <ArrowRightIcon />
      </Button>
    </form>
  )
}
