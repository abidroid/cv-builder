"use client"

import { useMutation } from "@tanstack/react-query"
import { DownloadIcon, PencilIcon } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { AtsReport } from "@/components/results/ats-report"
import { ChangeLog } from "@/components/results/change-log"
import { Choice } from "@/components/results/choice"
import { CoverLetter } from "@/components/results/cover-letter"
import { CVSheet } from "@/components/results/cv-sheet"
import { FactCheck } from "@/components/results/fact-check"
import { SideBySide } from "@/components/results/side-by-side"
import { GapAnalysis } from "@/components/review/gap-analysis"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { downloadFile, errorMessage } from "@/lib/api"
import { fileName } from "@/lib/format"
import type { FileFormat, Session, TemplateName } from "@/lib/types"

const LOOKS: Record<TemplateName, string> = { classic: "Classic", modern: "Modern" }
const DIFF_VIEWS = { columns: "Side by side", list: "List" }

/** Hand a fetched file to the browser's normal download. */
function saveFile(file: Blob, name: string) {
  const url = URL.createObjectURL(file)
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  // The browser needs a moment to start reading before the address is given back.
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

/** The finished CV with its downloads and reports. */
export function Results({ session, onEdit }: { session: Session; onEdit: () => void }) {
  const { cv, ats_after: after, ats_before: before, path } = session
  // Only the look of the files: changing it needs no new CV.
  const [template, setTemplate] = useState<TemplateName>("classic")
  const [diffView, setDiffView] = useState<keyof typeof DIFF_VIEWS>("columns")
  const download = useMutation({
    mutationFn: async ({ document, format }: { document: "cv" | "cover-letter"; format: FileFormat }) => {
      const title = document === "cv" ? "CV" : "Cover-Letter"
      const file = await downloadFile(session.id, document, format, template)
      saveFile(file, fileName(cv?.contact.full_name, title, format))
    },
    onError: (error) => toast.error(errorMessage(error)),
  })
  if (!cv || !after) return null

  return (
    <Tabs defaultValue="cv" className="gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <TabsList className="group-data-horizontal/tabs:h-10">
          <TabsTrigger value="cv" className="px-3 sm:px-4">
            CV
          </TabsTrigger>
          <TabsTrigger value="ats" className="px-3 sm:px-4">
            ATS {Math.round(after.score)}
          </TabsTrigger>
          {path === "B" && (
            <TabsTrigger value="changes" className="px-3 sm:px-4">
              Changes
            </TabsTrigger>
          )}
          <TabsTrigger value="facts" className="px-3 sm:px-4">
            Fact check
          </TabsTrigger>
          <TabsTrigger value="letter" className="px-3 sm:px-4">
            Letter
          </TabsTrigger>
        </TabsList>
        <div className="flex flex-wrap items-center gap-2">
          <Choice label="Look of the files" options={LOOKS} value={template} onChange={setTemplate} />
          <Button variant="ghost" onClick={onEdit}>
            <PencilIcon /> Edit facts
          </Button>
          <Button
            variant="outline"
            disabled={download.isPending}
            onClick={() => download.mutate({ document: "cv", format: "docx" })}
          >
            <DownloadIcon /> CV, Word
          </Button>
          <Button
            disabled={download.isPending}
            onClick={() => download.mutate({ document: "cv", format: "pdf" })}
          >
            <DownloadIcon /> CV, PDF
          </Button>
        </div>
      </div>
      <TabsContent value="cv" className="space-y-4">
        <p className="text-muted-foreground">Click a line to see the words of yours that prove it.</p>
        <CVSheet session={session} cv={cv} template={template} />
      </TabsContent>
      <TabsContent value="ats">
        <AtsReport before={before} after={after} />
      </TabsContent>
      {path === "B" && (
        <TabsContent value="changes" className="space-y-6">
          <GapAnalysis session={session} />
          <Choice label="View of the changes" options={DIFF_VIEWS} value={diffView} onChange={setDiffView} />
          {diffView === "columns" ? (
            <SideBySide session={session} cv={cv} />
          ) : (
            <ChangeLog changes={session.change_log} />
          )}
        </TabsContent>
      )}
      <TabsContent value="facts">
        <FactCheck session={session} />
      </TabsContent>
      <TabsContent value="letter">
        <CoverLetter
          session={session}
          template={template}
          isDownloading={download.isPending}
          onDownload={(format) => download.mutate({ document: "cover-letter", format })}
        />
      </TabsContent>
    </Tabs>
  )
}
