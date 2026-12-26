"use client"

import { FileTextIcon, UploadIcon, XIcon } from "lucide-react"
import { useId, useState } from "react"

import { Button } from "@/components/ui/button"
import { fileProblem } from "@/lib/format"
import { cn } from "@/lib/utils"

interface FilePickerProps {
  label: string
  file: File | null
  onChange: (file: File | null) => void
}

/** Choose a file by clicking, by keyboard or by dropping it. */
export function FilePicker({ label, file, onChange }: FilePickerProps) {
  const id = useId()
  const [problem, setProblem] = useState<string | null>(null)
  const [isOver, setIsOver] = useState(false)

  /** Keep the file only if the server could accept it. */
  function choose(chosen: File | undefined) {
    if (!chosen) return
    const found = fileProblem(chosen)
    setProblem(found)
    onChange(found ? null : chosen)
  }

  if (file) {
    return (
      <div className="flex items-center gap-3 rounded-xl border bg-card px-4 py-3">
        <FileTextIcon className="size-5 shrink-0 text-muted-foreground" />
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{file.name}</span>
        <span className="text-xs text-muted-foreground">{Math.ceil(file.size / 1024)} KB</span>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={`Remove ${file.name}`}
          onClick={() => onChange(null)}
        >
          <XIcon />
        </Button>
      </div>
    )
  }
  return (
    <div className="space-y-2">
      <label
        htmlFor={id}
        onDragOver={(event) => {
          event.preventDefault()
          setIsOver(true)
        }}
        onDragLeave={() => setIsOver(false)}
        onDrop={(event) => {
          event.preventDefault()
          setIsOver(false)
          choose(event.dataTransfer.files[0])
        }}
        className={cn(
          "flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors focus-within:border-ring hover:border-primary/60",
          isOver && "border-primary bg-verified-soft",
        )}
      >
        <UploadIcon className="size-5 text-muted-foreground" />
        <span className="font-medium">{label}</span>
        <span className="text-sm text-muted-foreground">PDF, DOCX, TXT or MD, up to 5 MB</span>
        <input
          id={id}
          type="file"
          accept=".pdf,.docx,.txt,.md"
          className="sr-only"
          onChange={(event) => choose(event.target.files?.[0])}
        />
      </label>
      {problem && (
        <p role="alert" className="text-sm text-rejected">
          {problem}
        </p>
      )}
    </div>
  )
}
