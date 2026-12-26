"use client"

import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useSyncExternalStore } from "react"

import * as api from "@/lib/api"

/**
 * Login state for any component.
 *
 * `token` is undefined while the page is being built or starts up (localStorage
 * exists only in the browser), null when logged out.
 */
export function useAuth() {
  const queryClient = useQueryClient()
  const token = useSyncExternalStore(api.tokenStore.subscribe, api.tokenStore.get, () => undefined)
  const { data: user } = useQuery({
    // The token is part of the key, so a new login never shows the old user.
    queryKey: ["me", token],
    queryFn: api.getMe,
    enabled: Boolean(token),
    staleTime: Infinity,
  })

  /** Log in, after forgetting everything that belonged to the previous user. */
  async function login(email: string, password: string) {
    queryClient.clear()
    await api.login(email, password)
  }

  /** Log out. Loading a fresh page also empties everything held in memory. */
  function logout() {
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/")
    api.tokenStore.clear()
  }

  return { token, user, login, logout }
}
