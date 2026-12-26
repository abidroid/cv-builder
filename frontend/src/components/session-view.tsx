"use client"

import { ActivityIcon, LoaderCircleIcon } from "lucide-react"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { useEffect, useRef, useState } from "react"

import { ActivityPanel } from "@/components/activity/activity-panel"
import { InterviewChat } from "@/components/interview/interview-chat"
import { ErrorNotice, Notice } from "@/components/layout/notice"
import { PageSkeleton } from "@/components/layout/require-auth"
import { Results } from "@/components/results/results"
import { GapAnalysis } from "@/components/review/gap-analysis"
import { ProfileReview } from "@/components/review/profile-review"
import { StageStepper } from "@/components/stage-stepper"
import { FitBadge } from "@/components/status"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { useSession } from "@/hooks/use-session"
import type { Activity, Session } from "@/lib/types"

/** Load the session named in the address and show the screen for its stage. */
export function SessionView() {
  const id = useSearchParams().get("id") ?? ""
  const { data: session, error, isPending } = useSession(id)

  // A new stage is a new screen, so start reading at the top.
  const stage = session?.stage
  const lastStage = useRef(stage)
  useEffect(() => {
    if (lastStage.current && stage !== lastStage.current) window.scrollTo({ top: 0 })
    lastStage.current = stage
  }, [stage])

  if (isPending) return <PageSkeleton />
  // Old data stays on screen if only a later refresh failed.
  if (!session) {
    return (
      <div className="mx-auto w-full max-w-xl space-y-6 px-4 py-20">
        <h1 className="text-4xl">This CV cannot be opened</h1>
        <ErrorNotice error={error} />
        <Button asChild>
          <Link href="/sessions/">Go to my CVs</Link>
        </Button>
      </div>
    )
  }
  return (
    <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-8">
        <SessionHeader session={session} />
        <Warnings session={session} />
        {/* A new session starts with fresh screens, not with the last one's half-typed text. */}
        <StageScreen key={session.id} session={session} />
      </div>
      <ActivitySidebar activity={session.activity} />
    </div>
  )
}

/** The activity log beside the page. It scrolls down by itself when an agent adds a line. */
function ActivitySidebar({ activity }: { activity: Activity[] }) {
  const box = useRef<HTMLDivElement>(null)
  const shown = useRef(activity.length)
  useEffect(() => {
    if (activity.length > shown.current) {
      box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" })
    }
    shown.current = activity.length
  }, [activity.length])

  return (
    <aside className="max-lg:hidden">
      <div
        ref={box}
        className="sticky top-24 max-h-[calc(100dvh-7rem)] overflow-y-auto border-l pr-3 pl-6 [scrollbar-width:thin]"
      >
        <h2 className="mb-3 text-xl">Agent activity</h2>
        <ActivityPanel activity={activity} />
      </div>
    </aside>
  )
}

/** Job title, fit, progress and (on small screens) the button that opens the activity log. */
function SessionHeader({ session }: { session: Session }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h1 className="text-3xl sm:text-4xl">{session.job?.role || "Your CV"}</h1>
        {session.gap_report && <FitBadge fit={session.gap_report.assessment.fit} />}
        <Sheet>
          <SheetTrigger asChild>
            <Button variant="outline" className="ml-auto lg:hidden">
              <ActivityIcon /> Agent activity
            </Button>
          </SheetTrigger>
          <SheetContent className="overflow-y-auto" aria-describedby={undefined}>
            <SheetHeader>
              <SheetTitle className="text-xl">Agent activity</SheetTitle>
            </SheetHeader>
            <div className="px-4 pb-8">
              <ActivityPanel activity={session.activity} />
            </div>
          </SheetContent>
        </Sheet>
      </div>
      <StageStepper stage={session.stage} />
    </div>
  )
}

/** What went wrong while reading the documents; never hidden from the user. */
function Warnings({ session }: { session: Session }) {
  const { removed_lines: removed, unreadable_pages: pages } = session
  return (
    <>
      {removed.length > 0 && (
        <Notice title="We removed instructions to an AI from your documents. No agent saw them.">
          <ul className="space-y-1">
            {removed.map((line, index) => (
              <li key={index} className="break-words">
                “{line}”
              </li>
            ))}
          </ul>
        </Notice>
      )}
      {pages.length > 0 && (
        <Notice title={`Could not read page ${pages.join(", ")} of your CV.`}>
          <p>Please add what is missing at the profile review.</p>
        </Notice>
      )}
    </>
  )
}

/** The stage, decided by the server, picks the screen. */
function StageScreen({ session }: { session: Session }) {
  const [isEditing, setIsEditing] = useState(false)

  switch (session.stage) {
    case "analysing":
      return <Working title="Reading your documents" text="This usually takes less than a minute." />
    case "interviewing":
      return (
        <>
          <GapAnalysis session={session} defaultOpen={session.history.length === 0} />
          <InterviewChat session={session} />
        </>
      )
    case "generating":
      return (
        <Working
          title="Writing and checking your CV"
          text="The Writer drafts, the Fact-Checker compares every line with your facts, and rejected lines go back. This takes about a minute; you can leave and return."
        />
      )
    case "done":
      return isEditing ? (
        <ProfileReview session={session} onClose={() => setIsEditing(false)} />
      ) : (
        <Results session={session} onEdit={() => setIsEditing(true)} />
      )
    default:
      return (
        <>
          {session.stage === "failed" && (
            <Notice tone="rejected" title="Writing the CV did not finish.">
              <p>Your answers and facts are safe. Check them and try again.</p>
            </Notice>
          )}
          <GapAnalysis session={session} />
          <ProfileReview session={session} />
        </>
      )
  }
}

/** Shown while the server works. The activity log beside it is the real progress. */
function Working({ title, text }: { title: string; text: string }) {
  return (
    <div role="status" className="flex flex-col gap-5 rounded-2xl border bg-card px-6 py-14 sm:px-10">
      <LoaderCircleIcon className="size-8 animate-spin text-primary" strokeWidth={1.6} />
      <h2 className="text-3xl">{title}</h2>
      <p className="max-w-prose leading-relaxed text-muted-foreground">{text}</p>
    </div>
  )
}
