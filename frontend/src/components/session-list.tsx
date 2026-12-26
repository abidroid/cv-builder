"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { PlusIcon, Trash2Icon } from "lucide-react"
import Link from "next/link"
import { toast } from "sonner"

import { ConfirmButton } from "@/components/confirm-button"
import { ErrorNotice } from "@/components/layout/notice"
import { PageSkeleton } from "@/components/layout/require-auth"
import { FitBadge } from "@/components/status"
import { Button } from "@/components/ui/button"
import { useAuth } from "@/hooks/use-auth"
import { deleteAccount, deleteSession, errorMessage, listSessions } from "@/lib/api"
import { shortDate } from "@/lib/format"
import { sessionUrl, STAGE_LABELS } from "@/lib/session"
import type { SessionSummary } from "@/lib/types"

/** All sessions of the user, with delete for one of them or for the whole account. */
export function SessionList() {
  const { user, logout } = useAuth()
  const queryClient = useQueryClient()
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: listSessions })
  const remove = useMutation({
    mutationFn: deleteSession,
    onSuccess: () => toast.success("Session deleted"),
    onError: (error) => toast.error(errorMessage(error)),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["sessions"] }),
  })
  const removeAccount = useMutation({
    mutationFn: deleteAccount,
    onSuccess: logout,
    onError: (error) => toast.error(errorMessage(error)),
  })

  if (sessions.isPending) return <PageSkeleton />
  return (
    <div className="mx-auto w-full max-w-5xl space-y-8 px-4 py-12 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-4xl">My CVs</h1>
          <p className="text-muted-foreground">Each one is deleted 7 days after you started it.</p>
        </div>
        <Button asChild size="lg">
          <Link href="/new/">
            <PlusIcon /> New CV
          </Link>
        </Button>
      </div>

      <ErrorNotice error={sessions.error} />
      {sessions.data?.length === 0 && (
        <div className="rounded-2xl border border-dashed px-6 py-16 text-center">
          <p className="font-heading text-2xl">Nothing here yet</p>
          <p className="mt-2 text-muted-foreground">
            Start with a job you want, and we will ask for the rest.
          </p>
        </div>
      )}
      {sessions.data && sessions.data.length > 0 && (
        <ul className="divide-y rounded-2xl border bg-card">
          {sessions.data.map((session) => (
            <SessionRow key={session.id} session={session} onDelete={() => remove.mutate(session.id)} />
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-6 text-sm text-muted-foreground">
        <span>{user && `Logged in as ${user.email}`}</span>
        <ConfirmButton
          title="Delete your account?"
          description="Your account and all your CVs are deleted for good."
          action="Delete everything"
          onConfirm={() => removeAccount.mutate()}
        >
          <Button variant="ghost" size="sm" className="text-rejected">
            Delete my account
          </Button>
        </ConfirmButton>
      </div>
    </div>
  )
}

/** One session: the whole row is a link, with the delete button on top of it. */
function SessionRow({ session, onDelete }: { session: SessionSummary; onDelete: () => void }) {
  const role = session.role || "Untitled job"
  return (
    <li className="relative flex items-center gap-4 px-5 py-4 transition-colors first:rounded-t-2xl last:rounded-b-2xl hover:bg-muted/60">
      <div className="min-w-0 flex-1 space-y-1">
        <Link href={sessionUrl(session.id)} className="font-heading text-xl after:absolute after:inset-0">
          {role}
        </Link>
        <p className="text-sm text-muted-foreground">
          {session.path === "A" ? "Built from scratch" : "Tailored CV"} · {STAGE_LABELS[session.stage]} ·
          deleted on {shortDate(session.expires_at)}
        </p>
      </div>
      {session.fit && (
        <span className="max-sm:hidden">
          <FitBadge fit={session.fit} />
        </span>
      )}
      {session.ats_after !== null && (
        <p className="text-right text-sm text-muted-foreground tabular-nums">
          ATS {session.ats_before !== null && `${Math.round(session.ats_before)} → `}
          <span className="text-lg font-medium text-foreground">{Math.round(session.ats_after)}</span>
        </p>
      )}
      <ConfirmButton
        title={`Delete “${role}”?`}
        description="The interview, your facts and the CV are deleted for good."
        action="Delete"
        onConfirm={onDelete}
      >
        <Button
          variant="ghost"
          size="icon"
          aria-label={`Delete ${role}`}
          className="relative z-10 text-muted-foreground hover:text-rejected"
        >
          <Trash2Icon />
        </Button>
      </ConfirmButton>
    </li>
  )
}
