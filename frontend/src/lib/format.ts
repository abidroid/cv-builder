/** Numbers, dates and files as people read them. */

/** `1234` ms -> `1.2 s`. */
export function seconds(ms: number): string {
  return `${(ms / 1000).toFixed(1)} s`
}

/** `3 Jan 2027`. */
export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  })
}

/** `1 fact`, `2 facts`. */
export function count(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? "" : "s"}`
}

/** `Ada-Test-CV.pdf`: a safe file name from the person's name. */
export function fileName(
  fullName: string | null | undefined,
  title: "CV" | "Cover-Letter",
  format: string,
): string {
  const name = (fullName ?? "").trim().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "")
  return `${name ? `${name}-` : ""}${title}.${format}`
}

const MAX_FILE_MB = 5

/**
 * Check a file before uploading it, for a quick answer.
 *
 * The server checks again and looks inside the file; this only saves a wait.
 *
 * @returns A message, or null if the file looks fine.
 */
export function fileProblem(file: File): string | null {
  if (!/\.(pdf|docx|txt|md)$/i.test(file.name)) return "Please choose a PDF, DOCX, TXT or MD file."
  if (file.size === 0) return "This file is empty."
  if (file.size > MAX_FILE_MB * 1024 * 1024) return `The file is larger than ${MAX_FILE_MB} MB.`
  return null
}
