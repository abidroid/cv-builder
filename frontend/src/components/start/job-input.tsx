"use client"

import { FilePicker } from "@/components/start/file-picker"
import { Input } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { cn } from "@/lib/utils"

const MIN_CHARS = 50
const MAX_CHARS = 15_000

/** The job description: the tab decides which of the three is sent. */
export interface JobSource {
  kind: "text" | "file" | "url"
  text: string
  file: File | null
  url: string
}

/** Whether the chosen kind of job description is filled in. */
export function isJobReady({ kind, text, file, url }: JobSource): boolean {
  if (kind === "text") {
    const length = text.trim().length
    return length >= MIN_CHARS && length <= MAX_CHARS
  }
  return kind === "file" ? file !== null : /^https?:\/\/\S+\.\S+/.test(url.trim())
}

interface JobInputProps {
  value: JobSource
  onChange: (value: JobSource) => void
}

/** Paste the job description, upload it, or give a link. */
export function JobInput({ value, onChange }: JobInputProps) {
  const length = value.text.trim().length
  const isWrongLength = length > MAX_CHARS || (length > 0 && length < MIN_CHARS)
  return (
    <Tabs
      value={value.kind}
      onValueChange={(kind) => onChange({ ...value, kind: kind as JobSource["kind"] })}
      className="gap-3"
    >
      <TabsList>
        <TabsTrigger value="text" className="px-4">
          Paste text
        </TabsTrigger>
        <TabsTrigger value="file" className="px-4">
          File
        </TabsTrigger>
        <TabsTrigger value="url" className="px-4">
          Link
        </TabsTrigger>
      </TabsList>
      <TabsContent value="text" className="space-y-2">
        <Textarea
          aria-label="Job description"
          aria-describedby="jd-length"
          placeholder="Paste the whole job posting here"
          className="max-h-96 min-h-56"
          value={value.text}
          onChange={(event) => onChange({ ...value, text: event.target.value })}
        />
        <p
          id="jd-length"
          className={cn("text-xs text-muted-foreground tabular-nums", isWrongLength && "text-rejected")}
        >
          {length.toLocaleString("en")} of {MIN_CHARS} to {MAX_CHARS.toLocaleString("en")} characters
        </p>
      </TabsContent>
      <TabsContent value="file">
        <FilePicker
          label="Choose the job description"
          file={value.file}
          onChange={(file) => onChange({ ...value, file })}
        />
      </TabsContent>
      <TabsContent value="url" className="space-y-2">
        <Input
          type="url"
          aria-label="Link to the job posting"
          placeholder="https://"
          value={value.url}
          onChange={(event) => onChange({ ...value, url: event.target.value })}
        />
        <p className="text-xs text-muted-foreground">
          The page must be public. If it cannot be read, paste the text instead.
        </p>
      </TabsContent>
    </Tabs>
  )
}
