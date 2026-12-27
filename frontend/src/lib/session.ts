/** Rules about sessions that several screens share. */
import type { Session, Stage } from "@/lib/types"

const POLL_MS = 2_000

/**
 * How long to wait before asking the server again.
 *
 * @returns Milliseconds while the server is working, `false` (stop) otherwise.
 */
export function pollInterval(session: Pick<Session, "stage" | "letter"> | undefined): number | false {
  const isWorking =
    session?.stage === "generating" ||
    session?.stage === "analysing" ||
    session?.letter?.status === "writing"
  return isWorking ? POLL_MS : false
}

/** The address of a session. A query parameter, because a static site has no dynamic routes. */
export function sessionUrl(id: string): string {
  return `/session/?id=${id}`
}

/**
 * Where to go after logging in.
 *
 * Only addresses inside our own site: a link like `/login?next=https://evil.example`
 * must not send people away.
 */
export function safeNext(next: string | null): string {
  return next && /^\/(?![/\\])/.test(next) ? next : "/sessions/"
}

export const STAGE_LABELS: Record<Stage, string> = {
  analysing: "Analysing",
  interviewing: "Interview",
  review: "Profile review",
  generating: "Writing",
  done: "Finished",
  failed: "Stopped",
}
