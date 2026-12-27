/** The side-by-side view: which lines belong together, and which words changed. */
import type { Change, CVDocument } from "@/lib/types"

/** A piece of a line; `isChanged` pieces are marked on the screen. */
export interface Piece {
  text: string
  isChanged: boolean
}

/** One row: the old line, the new line, and why. A side is empty if there is no such line. */
export interface DiffRow {
  kind: Change["kind"] | "same"
  section: Change["section"]
  before: string
  after: string
  reason: string
}

/** Compare words without case and punctuation, so "Excel." equals "Excel". */
const plain = (word: string) => word.toLowerCase().replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}+#%]+$/gu, "")

/** Join neighbouring words of the same sort, so the marking has no gaps. */
function toPieces(words: string[], kept: Set<number>): Piece[] {
  const pieces: Piece[] = []
  words.forEach((word, index) => {
    const isChanged = !kept.has(index)
    const last = pieces.at(-1)
    if (last?.isChanged === isChanged) last.text += ` ${word}`
    else pieces.push({ text: word, isChanged })
  })
  return pieces
}

/**
 * Mark the words that differ between two versions of a line.
 *
 * The words that stay are the longest common subsequence: the longest list of
 * words that appears in both lines in the same order. `longest[i][j]` is its
 * length for the lines from word i and word j on.
 */
export function diffWords(before: string, after: string): { before: Piece[]; after: Piece[] } {
  const old = before.split(/\s+/).filter(Boolean)
  const now = after.split(/\s+/).filter(Boolean)
  const longest = Array.from({ length: old.length + 1 }, () => new Array<number>(now.length + 1).fill(0))
  for (let i = old.length - 1; i >= 0; i--) {
    for (let j = now.length - 1; j >= 0; j--) {
      longest[i][j] =
        plain(old[i]) === plain(now[j])
          ? longest[i + 1][j + 1] + 1
          : Math.max(longest[i + 1][j], longest[i][j + 1])
    }
  }

  const keptOld = new Set<number>()
  const keptNew = new Set<number>()
  let i = 0
  let j = 0
  while (i < old.length && j < now.length) {
    if (plain(old[i]) === plain(now[j])) {
      keptOld.add(i++)
      keptNew.add(j++)
    } else if (longest[i + 1][j] >= longest[i][j + 1]) i++
    else j++
  }
  return { before: toPieces(old, keptOld), after: toPieces(now, keptNew) }
}

/**
 * Build the rows of the side-by-side view, section by section.
 *
 * The change log already knows which old line became which new one (by fact id).
 * Here we only add the lines that stayed the same, so the user sees the whole CV.
 *
 * @param summary The sentences of the finished CV's summary.
 */
export function diffRows(changes: Change[], cv: CVDocument, summary: string[]): DiffRow[] {
  const lines: [Change["section"], string[]][] = [
    ["summary", summary],
    ["experience", cv.experience.flatMap((job) => job.bullets)],
    ["projects", cv.projects],
    ["education", cv.education.flatMap((course) => course.details)],
    ["skills", cv.skills],
  ]
  return lines.flatMap(([section, texts]) => {
    const own = changes.filter((change) => change.section === section)
    const current = texts.map(
      (text): DiffRow =>
        own.find((change) => change.after === text) ?? {
          kind: "same",
          section,
          before: text,
          after: text,
          reason: "",
        },
    )
    return [...current, ...own.filter((change) => change.kind === "removed")]
  })
}
