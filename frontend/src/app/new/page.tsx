import type { Metadata } from "next"
import { Suspense } from "react"

import { RequireAuth } from "@/components/layout/require-auth"
import { StartForm } from "@/components/start/start-form"

export const metadata: Metadata = { title: "New CV" }

/** /new/: start a session. */
export default function NewPage() {
  return (
    <RequireAuth>
      <Suspense>
        <StartForm />
      </Suspense>
    </RequireAuth>
  )
}
