import type { Metadata } from "next"
import { Suspense } from "react"

import { RequireAuth } from "@/components/layout/require-auth"
import { SessionView } from "@/components/session-view"

export const metadata: Metadata = { title: "Your CV" }

/** /session/?id=...: one session, whatever stage it is in. */
export default function SessionPage() {
  return (
    <RequireAuth>
      <Suspense>
        <SessionView />
      </Suspense>
    </RequireAuth>
  )
}
