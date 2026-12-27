"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import * as api from "@/lib/api"
import { pollInterval } from "@/lib/session"
import type { ProfileUpdate, Session } from "@/lib/types"

const keyOf = (id: string) => ["session", id]

/** Read one session, and keep asking while the server is working on it. */
export function useSession(id: string) {
  return useQuery({
    queryKey: keyOf(id),
    queryFn: () => api.getSession(id),
    refetchInterval: (query) => pollInterval(query.state.data),
  })
}

/** The things a user can do with a session; each one refreshes what is on screen. */
export function useSessionActions(id: string) {
  const queryClient = useQueryClient()
  const show = (session: Session) => queryClient.setQueryData(keyOf(id), session)
  const reload = () => queryClient.invalidateQueries({ queryKey: keyOf(id) })
  // After "409: not in this state" our picture is outdated, e.g. because of a second tab.
  const onError = (error: Error) => {
    if (error instanceof api.ApiError && error.status === 409) return reload()
  }

  const answer = useMutation({
    mutationFn: (data: { questionId: string; text: string }) =>
      api.sendAnswer(id, data.questionId, data.text),
    onSuccess: show,
    onError,
  })
  const save = useMutation({
    mutationFn: (profile: ProfileUpdate) => api.saveProfile(id, profile),
    onSuccess: show,
    onError,
  })
  const generate = useMutation({
    mutationFn: () => api.generateCv(id),
    // The new stage is "generating", which starts the polling above.
    onSuccess: reload,
    onError,
  })
  const writeLetter = useMutation({
    mutationFn: () => api.writeCoverLetter(id),
    onSuccess: reload,
    onError,
  })
  return { answer, save, generate, writeLetter }
}
