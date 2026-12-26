import type { Metadata } from "next"

import { RequireAuth } from "@/components/layout/require-auth"
import { SessionList } from "@/components/session-list"

export const metadata: Metadata = { title: "My CVs" }

/** /sessions/: everything the user has started. */
export default function SessionsPage() {
  return (
    <RequireAuth>
      <SessionList />
    </RequireAuth>
  )
}
