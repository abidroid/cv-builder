"use client"

import { useRouter } from "next/navigation"
import { useEffect, type ReactNode } from "react"

import { Skeleton } from "@/components/ui/skeleton"
import { useAuth } from "@/hooks/use-auth"

/**
 * Show the page only to a logged-in user; send anybody else to the login page
 * and bring them back afterwards.
 *
 * This is for convenience. The real protection is the API, which checks the
 * token on every request.
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { token } = useAuth()
  const router = useRouter()

  useEffect(() => {
    if (token === null) {
      const here = window.location.pathname + window.location.search
      router.replace(`/login/?next=${encodeURIComponent(here)}`)
    }
  }, [token, router])

  return token ? children : <PageSkeleton />
}

/** Grey shapes while a page is loading. */
export function PageSkeleton() {
  return (
    <div className="mx-auto w-full max-w-5xl space-y-4 px-4 py-12 sm:px-6" aria-busy="true">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-40 w-full" />
      <Skeleton className="h-40 w-full" />
    </div>
  )
}
