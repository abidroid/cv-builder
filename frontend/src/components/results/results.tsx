"use client"

import { useMutation } from "@tanstack/react-query"
import { DownloadIcon, PencilIcon } from "lucide-react"
import { toast } from "sonner"

import { AtsReport } from "@/components/results/ats-report"
import { ChangeLog } from "@/components/results/change-log"
import { CVSheet } from "@/components/results/cv-sheet"
import { FactCheck } from "@/components/results/fact-check"
import { GapAnalysis } from "@/components/review/gap-analysis"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { downloadCv, errorMessage } from "@/lib/api"
import { cvFileName } from "@/lib/format"
import type { Session } from "@/lib/types"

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
  const download = useMutation({
    mutationFn: async (format: "pdf" | "docx") => {
      saveFile(await downloadCv(session.id, format), cvFileName(cv?.contact.full_name, format))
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
        </TabsList>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={onEdit}>
            <PencilIcon /> Edit facts
          </Button>
          <Button variant="outline" disabled={download.isPending} onClick={() => download.mutate("docx")}>
            <DownloadIcon /> Word
          </Button>
          <Button disabled={download.isPending} onClick={() => download.mutate("pdf")}>
            <DownloadIcon /> PDF
          </Button>
        </div>
      </div>
      <TabsContent value="cv" className="space-y-4">
        <p className="text-muted-foreground">Click a line to see the words of yours that prove it.</p>
        <CVSheet session={session} cv={cv} />
      </TabsContent>
      <TabsContent value="ats">
        <AtsReport before={before} after={after} />
      </TabsContent>
      {path === "B" && (
        <TabsContent value="changes" className="space-y-6">
          <GapAnalysis session={session} />
          <ChangeLog changes={session.change_log} />
        </TabsContent>
      )}
      <TabsContent value="facts">
        <FactCheck session={session} />
      </TabsContent>
    </Tabs>
  )
}
