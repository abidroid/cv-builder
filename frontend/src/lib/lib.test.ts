/** Unit tests of the pure functions: no browser, no server. */
import { afterEach, describe, expect, it, vi } from "vitest"

import { ApiError, getMe, login, shouldRetry, toApiError, tokenStore } from "@/lib/api"
import { diffRows, diffWords } from "@/lib/diff"
import { fileName, fileProblem } from "@/lib/format"
import {
  emptiedRows,
  findConflicts,
  groupRows,
  hasChanges,
  joinAll,
  keepOnly,
  newEntry,
  newRow,
  toRows,
  toUpdate,
} from "@/lib/profile"
import { letterLines, provenLines, summaryLines } from "@/lib/proof"
import { pollInterval, safeNext } from "@/lib/session"
import type { CandidateProfile, Change, Claim, CVDocument, Fact, Session } from "@/lib/types"

const fact = (id: string, type: Fact["type"], value: string, entry_id: string | null = null): Fact => ({
  id,
  type,
  value,
  entry_id,
  source: "interview",
  source_ref: "q1",
  quote: value,
})
const PROFILE: CandidateProfile = {
  contact: { full_name: "Ada Test", email: null, phone: null, location: null, links: [] },
  facts: [
    fact("f1", "title", "Analyst", "exp1"),
    fact("f2", "employer", "Northwind", "exp1"),
    fact("f3", "tool", "Tableau"),
  ],
}
const claim = (id: string, text: string, ...fact_ids: string[]): Claim => ({
  id,
  text,
  fact_ids,
  change_reason: "",
})

describe("api", () => {
  /** Replace the browser parts that Node does not have. */
  function fakeBrowser(response: Response, token: string | null) {
    const store = new Map(token ? [["cv-builder-token", token]] : [])
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
      removeItem: (key: string) => store.delete(key),
    })
    const fetch = vi.fn(async (...args: [string, RequestInit]) => (void args, response))
    vi.stubGlobal("fetch", fetch)
    return fetch
  }
  const error = (status: number) =>
    Response.json({ error: { code: "a_code", message: "A message", request_id: "r1" } }, { status })
  afterEach(() => vi.unstubAllGlobals())

  it("reads the API's error shape", async () => {
    expect(await toApiError(error(409))).toMatchObject({
      status: 409,
      code: "a_code",
      message: "A message",
      requestId: "r1",
    })
  })

  it("survives an error page that is not JSON", async () => {
    const page = new Response("<html>Bad gateway</html>", { status: 502 })
    expect(await toApiError(page)).toMatchObject({ status: 502, code: "http_error" })
  })

  it("sends the token, and forgets it when the server says it expired", async () => {
    const fetch = fakeBrowser(error(401), "old-token")
    await expect(getMe()).rejects.toThrow("A message")
    const headers = fetch.mock.calls[0][1].headers as Headers
    expect(headers.get("Authorization")).toBe("Bearer old-token")
    expect(tokenStore.get()).toBeNull()
  })

  it("sends the login as a form and keeps the token", async () => {
    const fetch = fakeBrowser(Response.json({ access_token: "new-token" }), null)
    await login("ada@example.com", "secret")
    expect(String(fetch.mock.calls[0][1].body)).toBe("username=ada%40example.com&password=secret")
    expect(tokenStore.get()).toBe("new-token")
  })

  it("repeats a read only when waiting can help", () => {
    expect(shouldRetry(0, new ApiError(503, "", ""))).toBe(true)
    expect(shouldRetry(2, new ApiError(503, "", ""))).toBe(false)
    expect(shouldRetry(0, new ApiError(404, "", ""))).toBe(false)
  })
})

describe("session", () => {
  it("polls only while the server is working", () => {
    expect(pollInterval({ stage: "generating", letter: null })).toBe(2_000)
    for (const stage of ["interviewing", "review", "done", "failed"] as const) {
      expect(pollInterval({ stage, letter: null })).toBe(false)
    }
    expect(pollInterval(undefined)).toBe(false)
  })

  it("polls while a cover letter is being written", () => {
    const letter = { document: null, fact_check: null, rejected_claims: [] }
    expect(pollInterval({ stage: "done", letter: { ...letter, status: "writing" } })).toBe(2_000)
    expect(pollInterval({ stage: "done", letter: { ...letter, status: "done" } })).toBe(false)
  })

  it("returns only to pages of this site after the login", () => {
    expect(safeNext("/session/?id=1")).toBe("/session/?id=1")
    for (const bad of [null, "", "https://evil.example", "//evil.example", "/\\evil.example"]) {
      expect(safeNext(bad)).toBe("/sessions/")
    }
  })
})

describe("profile", () => {
  it("sends unchanged, changed, new and deleted facts correctly", () => {
    const [title, employer] = toRows(PROFILE)
    const rows = [title, { ...employer, value: " Northwind Retail " }, { ...newRow("tool", null), value: "Excel" }]
    expect(toUpdate(PROFILE.contact, rows).facts).toEqual([
      { id: "f1", type: "title", value: "Analyst", entry_id: "exp1" },
      { id: "f2", type: "employer", value: "Northwind Retail", entry_id: "exp1" },
      { type: "tool", value: "Excel", entry_id: null },
    ])
  })

  it("turns empty contact fields into null", () => {
    const contact = { ...PROFILE.contact, phone: "  ", links: ["", " https://example.com "] }
    expect(toUpdate(contact, []).contact).toMatchObject({ phone: null, links: ["https://example.com"] })
  })

  it("gives a new job the next free number", () => {
    const added = newEntry(toRows(PROFILE), "exp")
    expect(new Set(added.map((row) => row.entry_id))).toEqual(new Set(["exp2"]))
    expect(newEntry(toRows(PROFILE), "edu")[0].entry_id).toBe("edu1")
  })

  it("groups facts by job and names the group", () => {
    const groups = groupRows(toRows(PROFILE))
    expect(groups.map((group) => [group.title, group.rows.length])).toEqual([
      ["Analyst · Northwind", 2],
      ["Skills and everything else", 1],
    ])
  })

  it("notices changes, but not an empty new row", () => {
    const rows = toRows(PROFILE)
    expect(hasChanges(PROFILE, PROFILE.contact, rows)).toBe(false)
    expect(hasChanges(PROFILE, PROFILE.contact, [...rows, newRow("skill", null)])).toBe(false)
    expect(hasChanges(PROFILE, PROFILE.contact, rows.slice(1))).toBe(true)
  })

  it("finds two dates for one job, but not many tasks or another spelling", () => {
    const facts = [
      fact("f1", "date", "2019 – 2021", "exp1"),
      fact("f2", "date", "2020", "exp1"),
      fact("f3", "date", "2015", "exp2"),
      fact("f4", "title", "Data  Analyst", "exp1"),
      fact("f5", "title", "data analyst", "exp1"),
      fact("f6", "achievement", "Made reports", "exp1"),
      fact("f7", "achievement", "Trained staff", "exp1"),
      fact("f8", "tool", "SQL"),
      fact("f9", "tool", "Excel"),
    ]
    const conflicts = findConflicts(toRows({ ...PROFILE, facts }))
    expect(conflicts.map((rows) => rows.map((row) => row.key))).toEqual([["f1", "f2"]])
    const sameDate = [facts[0], fact("f2", "date", "2019 - 2021", "exp1")]
    expect(findConflicts(toRows({ ...PROFILE, facts: sameDate }))).toEqual([])
  })

  it("settles a conflict with one value or with both", () => {
    const facts = [
      fact("f1", "title", "Junior Tester", "exp1"),
      fact("f2", "title", "Tester", "exp1"),
      fact("f3", "title", "Clerk", "exp2"),
    ]
    const rows = toRows({ ...PROFILE, facts })
    const [conflict] = findConflicts(rows)
    const chosen = keepOnly(rows, conflict[1])
    expect(chosen.map((row) => row.value)).toEqual(["Tester", "Clerk"])
    const joined = joinAll(rows, conflict)
    expect(joined.map((row) => row.value)).toEqual(["Junior Tester, Tester", "Clerk"])
    expect([findConflicts(chosen), findConflicts(joined)]).toEqual([[], []])
  })

  it("reports a saved fact that was emptied", () => {
    const [first, ...rest] = toRows(PROFILE)
    expect(emptiedRows([{ ...first, value: " " }, ...rest])).toHaveLength(1)
  })
})

describe("proof", () => {
  const session = {
    profile: PROFILE,
    claims: [claim("c1", "One.", "f1"), claim("c2", "Two.", "f1", "f2"), claim("c3", "Tableau", "f3")],
    fact_check: { verdicts: [{ claim_id: "c3", verdict: "supported", reason: "", layer: "rules" }] },
  } as unknown as Session

  it("links each line to its facts and verdict", () => {
    const lines = provenLines(session)
    expect(lines.map((line) => line.facts.map((f) => f.id))).toEqual([["f1"], ["f1", "f2"], ["f3"]])
    expect(lines[2].verdict?.verdict).toBe("supported")
  })

  it("links the sentences of the letter to the letter's own verdicts", () => {
    const verdicts = [{ claim_id: "c1", verdict: "supported", reason: "", layer: "llm" }]
    const letter = { document: { body: [[claim("c1", "I use Tableau.", "f3")]] }, fact_check: { verdicts } }
    const [line] = letterLines({ ...session, letter } as unknown as Session)
    expect([line.facts[0].value, line.verdict?.layer]).toEqual(["Tableau", "llm"])
    expect(letterLines({ ...session, letter: null })).toEqual([])
  })

  it("finds the summary's sentences", () => {
    const lines = provenLines(session)
    expect(summaryLines(lines, "One. Two.").map((line) => line.claim.id)).toEqual(["c1", "c2"])
    expect(summaryLines(lines, "")).toEqual([])
    expect(summaryLines(lines, "Something else")).toEqual([])
  })
})

describe("diff", () => {
  const changed = (pieces: { text: string; isChanged: boolean }[]) =>
    pieces.filter((piece) => piece.isChanged).map((piece) => piece.text)

  it("marks only the words that differ", () => {
    const { before, after } = diffWords("Made weekly reports in Excel", "Built weekly sales reports in Excel.")
    expect(changed(before)).toEqual(["Made"])
    expect(changed(after)).toEqual(["Built", "sales"])
    expect(after.map((piece) => piece.text).join(" ")).toBe("Built weekly sales reports in Excel.")
  })

  it("keeps C, C++ and C# apart, and copes with an empty side", () => {
    expect(changed(diffWords("C", "C++").after)).toEqual(["C++"])
    expect(diffWords("", "New line")).toEqual({ before: [], after: [{ text: "New line", isChanged: true }] })
  })

  it("shows every line: changed, unchanged and left out", () => {
    const change = (kind: Change["kind"], section: Change["section"], before: string, after: string) =>
      ({ kind, section, before, after, reason: "Because" }) satisfies Change
    const cv = {
      summary: "Analyst.",
      experience: [{ employer: "", title: "", dates: "", bullets: ["Kept", "New words"] }],
      projects: [],
      education: [],
      skills: ["SQL"],
    } as unknown as CVDocument
    const changes = [
      change("reworded", "experience", "Old words", "New words"),
      change("removed", "experience", "Gone", ""),
    ]
    expect(diffRows(changes, cv, ["Analyst."]).map((row) => [row.kind, row.before, row.after])).toEqual([
      ["same", "Analyst.", "Analyst."],
      ["same", "Kept", "Kept"],
      ["reworded", "Old words", "New words"],
      ["removed", "Gone", ""],
      ["same", "SQL", "SQL"],
    ])
  })
})

describe("files", () => {
  it("refuses a wrong type, an empty and a huge file", () => {
    expect(fileProblem(new File(["x"], "cv.PDF"))).toBeNull()
    expect(fileProblem(new File(["x"], "cv.exe"))).toMatch(/PDF/)
    expect(fileProblem(new File([], "cv.pdf"))).toMatch(/empty/)
    expect(fileProblem(new File([new Uint8Array(5 * 1024 * 1024 + 1)], "cv.pdf"))).toMatch(/5 MB/)
  })

  it("makes a safe file name", () => {
    expect(fileName("Ada O'Test", "CV", "pdf")).toBe("Ada-O-Test-CV.pdf")
    expect(fileName(null, "Cover-Letter", "docx")).toBe("Cover-Letter.docx")
  })
})
