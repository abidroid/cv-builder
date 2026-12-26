"use client"

import { SendHorizontalIcon } from "lucide-react"
import { useEffect, useRef, useState } from "react"

import { ErrorNotice, Notice } from "@/components/layout/notice"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { useSessionActions } from "@/hooks/use-session"
import type { Question, Session } from "@/lib/types"

const MAX_CHARS = 2_000
const KIND_LABELS: Record<Question["kind"], string> = {
  opening: "",
  follow_up: "Follow-up",
  related: "Something similar?",
}

/** The interview: earlier answers, the open question and the answer box. */
export function InterviewChat({ session }: { session: Session }) {
  const { question, history, questions_asked: asked, max_questions: max } = session
  const { answer } = useSessionActions(session.id)
  const [text, setText] = useState("")
  const end = useRef<HTMLDivElement>(null)

  // Bring the open question into view. Not at the very start: there the gap analysis
  // above the chat is what the user should read first.
  const seen = useRef(history.length === 0 ? question?.id : undefined)
  useEffect(() => {
    if (question?.id !== seen.current || answer.isPending) {
      end.current?.scrollIntoView({ behavior: "smooth", block: "end" })
    }
    seen.current = question?.id
  }, [question?.id, answer.isPending])

  if (!question) return null
  const questionId = question.id

  /** Send an answer. The typed text is only cleared once the server has it. */
  function send(message: string) {
    if (!message.trim() || answer.isPending) return
    answer.mutate({ questionId, text: message }, { onSuccess: () => setText("") })
  }

  return (
    <section aria-label="Interview" className="space-y-6">
      <div className="space-y-2">
        <p className="text-sm text-muted-foreground tabular-nums">
          Question {asked} of at most {max}
        </p>
        <div className="flex gap-1" aria-hidden>
          {Array.from({ length: max }, (_, index) => (
            <span
              key={index}
              className={index < asked ? "h-1 flex-1 rounded-full bg-primary" : "h-1 flex-1 rounded-full bg-muted"}
            />
          ))}
        </div>
      </div>

      <div className="space-y-6">
        {history.map((exchange, index) => (
          <div key={index} className="space-y-3">
            <Asked question={exchange.question} />
            <Answered text={exchange.answer} />
          </div>
        ))}
        <div aria-live="polite" className="space-y-4">
          {question.notice && <Notice title={question.notice} />}
          <Asked question={question} isOpen />
        </div>
        {answer.isPending && (
          <>
            <Answered text={answer.variables.text} />
            <p role="status" className="animate-pulse text-sm text-muted-foreground">
              Reading your answer…
            </p>
          </>
        )}
      </div>

      <form
        className="sticky bottom-0 space-y-3 border-t bg-background pt-4 pb-5"
        onSubmit={(event) => {
          event.preventDefault()
          send(text)
        }}
      >
        <ErrorNotice error={answer.error} />
        <Textarea
          aria-label="Your answer"
          placeholder="Answer in your own words"
          className="max-h-60 min-h-24 text-base md:text-base"
          maxLength={MAX_CHARS}
          value={text}
          disabled={answer.isPending}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // isComposing: Enter also confirms a character in some keyboards (e.g. Chinese).
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              send(text)
            }
          }}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={answer.isPending}
            onClick={() => send("I don't have it")}
          >
            I don’t have it
          </Button>
          <Button
            type="button"
            variant="ghost"
            disabled={answer.isPending}
            onClick={() => send("skip")}
          >
            Skip
          </Button>
          {text.length > MAX_CHARS - 300 && (
            <span className="text-xs text-muted-foreground tabular-nums">
              {MAX_CHARS - text.length} characters left
            </span>
          )}
          <Button type="submit" className="ml-auto" disabled={answer.isPending || !text.trim()}>
            Send <SendHorizontalIcon />
          </Button>
        </div>
      </form>
      <div ref={end} />
    </section>
  )
}

/** A question of the Interviewer. */
function Asked({ question, isOpen = false }: { question: Question; isOpen?: boolean }) {
  const label = KIND_LABELS[question.kind]
  return (
    <div className="max-w-[46rem]">
      {label && <p className="mb-1 text-xs font-medium text-muted-foreground">{label}</p>}
      <p className={isOpen ? "font-heading text-2xl leading-snug" : "leading-relaxed text-muted-foreground"}>
        {question.text}
      </p>
    </div>
  )
}

/** An answer of the user, exactly as typed. */
function Answered({ text }: { text: string }) {
  return (
    <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-secondary px-4 py-2.5 leading-relaxed break-words whitespace-pre-wrap">
      {text}
    </p>
  )
}
