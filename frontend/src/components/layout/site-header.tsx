"use client"

import { CheckIcon, LogOutIcon, PlusIcon } from "lucide-react"
import Link from "next/link"

import { ThemeToggle } from "@/components/layout/theme-toggle"
import { Button } from "@/components/ui/button"
import { useAuth } from "@/hooks/use-auth"

/** The bar at the top of every page. */
export function SiteHeader() {
  const { token, user, logout } = useAuth()
  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur-md print:hidden">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-2 px-4 sm:px-6">
        <Link href="/" className="mr-auto flex items-center gap-2.5">
          <span className="grid size-7 place-items-center rounded-md bg-primary text-primary-foreground">
            <CheckIcon className="size-4" strokeWidth={3} />
          </span>
          <span className="font-heading text-xl font-medium tracking-tight">CV Builder</span>
        </Link>
        {token && (
          <>
            <Button variant="ghost" asChild>
              <Link href="/sessions/">My CVs</Link>
            </Button>
            <Button variant="outline" asChild className="max-sm:hidden">
              <Link href="/new/">
                <PlusIcon /> New CV
              </Link>
            </Button>
          </>
        )}
        {token === null && (
          <>
            <Button variant="ghost" asChild>
              <Link href="/login/">Log in</Link>
            </Button>
            <Button asChild className="max-sm:hidden">
              <Link href="/signup/">Sign up</Link>
            </Button>
          </>
        )}
        <ThemeToggle />
        {token && (
          <Button
            variant="ghost"
            size="icon"
            onClick={logout}
            aria-label={`Log out ${user?.full_name ?? ""}`}
            title="Log out"
          >
            <LogOutIcon />
          </Button>
        )}
      </div>
    </header>
  )
}
