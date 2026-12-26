import { ArrowRightIcon, CheckIcon, FileTextIcon, MessagesSquareIcon, XIcon } from "lucide-react"
import Link from "next/link"

import { Button } from "@/components/ui/button"

const PATHS = [
  {
    path: "A",
    icon: MessagesSquareIcon,
    title: "Build from scratch",
    text: "No CV yet? Answer up to 12 questions about this one job. Say “skip” or “I don’t have it” whenever that is the truth.",
    action: "Start the interview",
  },
  {
    path: "B",
    icon: FileTextIcon,
    title: "Tailor my CV",
    text: "Upload your CV. See what matches the job and what is missing, then compare the ATS score before and after.",
    action: "Upload a CV",
  },
]

const AGENTS = [
  ["Analyst", "Reads the job description and your CV, and finds the gaps."],
  ["Interviewer", "Asks only what this job needs and your CV does not say."],
  ["Writer", "Words each line from your facts, and names the facts it used."],
  ["Fact-Checker", "Compares every line with those facts and sends back what does not hold."],
]

/** The landing page. */
export default function HomePage() {
  return (
    <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
      <section className="grid items-center gap-12 py-16 lg:grid-cols-[1.05fr_1fr] lg:py-24">
        <div className="max-w-xl space-y-7">
          <h1 className="text-5xl leading-[1.05] sm:text-6xl">
            A CV you can defend, line by line.
          </h1>
          <p className="text-lg leading-relaxed text-muted-foreground">
            Tailored to one job, written only from what you said. If you never mentioned it, it is
            not on your CV.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button size="lg" asChild>
              <Link href="/new/">
                Start a CV <ArrowRightIcon />
              </Link>
            </Button>
            <Button size="lg" variant="outline" asChild>
              <Link href="/sessions/">My CVs</Link>
            </Button>
          </div>
        </div>
        <ProofExample />
      </section>

      <section className="grid gap-4 pb-20 md:grid-cols-2">
        {PATHS.map(({ path, icon: Icon, title, text, action }) => (
          <Link
            key={path}
            href={`/new/?path=${path}`}
            className="group flex flex-col gap-4 rounded-2xl border bg-card p-7 transition-colors hover:border-primary/60 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
          >
            <Icon className="size-6 text-muted-foreground" strokeWidth={1.6} />
            <h2 className="text-2xl">{title}</h2>
            <p className="leading-relaxed text-muted-foreground">{text}</p>
            <span className="mt-auto flex items-center gap-1.5 pt-2 text-sm font-medium text-primary">
              {action}
              <ArrowRightIcon className="size-4 transition-transform group-hover:translate-x-1" />
            </span>
          </Link>
        ))}
      </section>

      <section className="border-t py-16">
        <h2 className="max-w-lg text-3xl">Four agents, and one of them only says no.</h2>
        <ol className="mt-10 grid gap-x-8 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">
          {AGENTS.map(([name, text]) => (
            <li key={name} className="space-y-2 border-t-2 border-foreground pt-4">
              <h3 className="text-xl">{name}</h3>
              <p className="text-sm leading-relaxed text-muted-foreground">{text}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}

/** A made-up example that shows the idea: one line with its proof, one line stopped. */
function ProofExample() {
  return (
    <figure className="space-y-4">
      <div className="rounded-2xl border bg-card p-6 shadow-xl shadow-foreground/5 sm:p-8">
        <p className="font-heading text-lg leading-snug sm:text-xl">
          Built weekly sales dashboards in Power BI for 12 stores.
        </p>
        <p className="mt-4 flex items-center gap-2 text-sm font-medium text-verified">
          <CheckIcon className="size-4" strokeWidth={3} /> Supported
        </p>
        <blockquote className="mt-3 border-l-2 border-verified pl-4 text-sm leading-relaxed text-muted-foreground">
          “every Monday I made the sales dashboard in Power BI, for our 12 stores”
          <footer className="mt-1 text-xs">Interview, question 4</footer>
        </blockquote>
      </div>
      <div className="rounded-2xl border border-dashed p-6 sm:ml-10 sm:p-8">
        <p className="font-heading text-lg leading-snug text-muted-foreground line-through decoration-rejected/70 sm:text-xl">
          Increased sales by 30% through data-driven insights.
        </p>
        <p className="mt-4 flex items-start gap-2 text-sm font-medium text-rejected">
          <XIcon className="mt-0.5 size-4 shrink-0" strokeWidth={3} />
          Unsupported: you never gave the number 30
        </p>
      </div>
      <figcaption className="text-xs text-muted-foreground sm:ml-10">
        Example with an invented person.
      </figcaption>
    </figure>
  )
}
