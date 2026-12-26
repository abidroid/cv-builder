"use client"

import { useMutation } from "@tanstack/react-query"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useEffect, type FormEvent } from "react"

import { ErrorNotice } from "@/components/layout/notice"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useAuth } from "@/hooks/use-auth"
import { signup } from "@/lib/api"
import { safeNext } from "@/lib/session"

/** Log in, or create an account and log in with it straight away. */
export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const { token, login } = useAuth()
  const router = useRouter()
  const next = safeNext(useSearchParams().get("next"))
  const isSignup = mode === "signup"

  const submit = useMutation({
    mutationFn: async (form: FormData) => {
      const email = String(form.get("email"))
      const password = String(form.get("password"))
      if (isSignup) await signup({ email, password, full_name: String(form.get("full_name")) })
      await login(email, password)
    },
  })

  // Runs after a successful login, and for visitors who are logged in already.
  useEffect(() => {
    if (token) router.replace(next)
  }, [token, next, router])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    submit.mutate(new FormData(event.currentTarget))
  }

  const other = isSignup ? "/login/" : "/signup/"
  return (
    <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center gap-8 px-4 py-16">
      <div className="space-y-2">
        <h1 className="text-4xl">{isSignup ? "Create your account" : "Welcome back"}</h1>
        <p className="text-muted-foreground">
          {isSignup
            ? "Your CVs are visible to you only and are deleted after 7 days."
            : "Log in to continue where you stopped."}
        </p>
      </div>
      <form onSubmit={handleSubmit} className="space-y-5">
        {isSignup && (
          <div className="space-y-2">
            <Label htmlFor="full_name">Full name</Label>
            <Input id="full_name" name="full_name" autoComplete="name" maxLength={200} required />
          </div>
        )}
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input id="email" name="email" type="email" autoComplete="email" required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete={isSignup ? "new-password" : "current-password"}
            minLength={isSignup ? 8 : undefined}
            maxLength={128}
            required
          />
          {isSignup && <p className="text-xs text-muted-foreground">At least 8 characters.</p>}
        </div>
        <ErrorNotice error={submit.error} />
        <Button type="submit" size="lg" className="w-full" disabled={submit.isPending}>
          {submit.isPending ? "One moment…" : isSignup ? "Sign up" : "Log in"}
        </Button>
      </form>
      <p className="text-sm text-muted-foreground">
        {isSignup ? "Already have an account?" : "New here?"}{" "}
        <Link
          href={`${other}?next=${encodeURIComponent(next)}`}
          className="font-medium text-primary underline-offset-4 hover:underline"
        >
          {isSignup ? "Log in" : "Create an account"}
        </Link>
      </p>
    </div>
  )
}
