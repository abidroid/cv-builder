import { CircleAlertIcon, ShieldAlertIcon, type LucideIcon } from "lucide-react"
import type { ReactNode } from "react"

import { ApiError, errorMessage } from "@/lib/api"
import { cn } from "@/lib/utils"

interface NoticeProps {
  title: string
  children?: ReactNode
  tone?: "caution" | "rejected"
  icon?: LucideIcon
}

/** A coloured box for something the user should know. */
export function Notice({ title, children, tone = "caution", icon: Icon = ShieldAlertIcon }: NoticeProps) {
  return (
    <div
      role={tone === "rejected" ? "alert" : "status"}
      className={cn(
        "flex gap-3 rounded-xl px-4 py-3 text-sm",
        tone === "caution" ? "bg-caution-soft" : "bg-rejected-soft",
      )}
    >
      <Icon
        className={cn("mt-0.5 size-4 shrink-0", tone === "caution" ? "text-caution" : "text-rejected")}
      />
      <div className="min-w-0 space-y-1">
        <p className="font-medium">{title}</p>
        {children}
      </div>
    </div>
  )
}

/** Show a failed request in the API's own words, with the id that leads to its logs. */
export function ErrorNotice({ error, title }: { error: unknown; title?: string }) {
  if (!error) return null
  const requestId = error instanceof ApiError ? error.requestId : null
  return (
    <Notice tone="rejected" icon={CircleAlertIcon} title={title ?? errorMessage(error)}>
      {title && <p>{errorMessage(error)}</p>}
      {requestId && (
        <p className="font-mono text-xs break-all text-muted-foreground">Request {requestId}</p>
      )}
    </Notice>
  )
}
