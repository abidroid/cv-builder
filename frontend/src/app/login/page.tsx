import type { Metadata } from "next"
import { Suspense } from "react"

import { AuthForm } from "@/components/auth-form"

export const metadata: Metadata = { title: "Log in" }

/** /login/. Suspense is needed because the address is only known in the browser. */
export default function LoginPage() {
  return (
    <Suspense>
      <AuthForm mode="login" />
    </Suspense>
  )
}
