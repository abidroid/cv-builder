# EVAL.md: does it work, and are four agents better than one?

**Short answer**

- By the rule I fixed before the run, **the single agent wins**: 0.4% invented lines against 0.6% for the
  four agents, a higher quality score, and a lower cost.
- The fabrication gap is **one line** (1 of 256 against 2 of 340). That is noise, not evidence.
- The four agents kept **every** original employer, title, date and degree. The single agent lost some in 3 of 8 CVs.
- The target of 0% fabrication was **missed**. All three confirmed lines are listed below.
- The Fact-Checker stopped 8 claims, but **the fabrication rate is the same with and without it**.

Run of 27 December 2026: 16 cases, 3 systems, no failed case. Raw data: `evals/results/2026-12-27/`.

## 1. Method

**Cases.** 16 invented people and jobs: 8 for Path A (from scratch, with a hidden fact sheet) and 8 for
Path B (an existing CV). They include a career switcher, a junior applying for a senior job, weak matches,
unclear dates, a refusing candidate, and two-column, table and scanned CVs.

**Systems**

| Name | What it is |
| --- | --- |
| `multi_agent` | The product: Analyst, Interviewer, Writer, Fact-Checker |
| `no_fact_checker` | The Writer's first draft from the same runs, so luck cannot explain a difference |
| `single_agent` | One Sonnet 5.5 agent in one conversation, with the same prompts, rule checks and question limit |

**Simulated candidate.** In Path A, Haiku picks which sentences of the fact sheet answer a question, and code
returns them word for word. It cannot invent an answer.

**Metrics**

| Metric | How it is computed |
| --- | --- |
| Fabrication rate | Unsupported or overstated lines ÷ all lines on the final CVs. Lines are summary sentences, bullets, skills, employers, titles, dates, degrees, certificates and languages. The judge compares each with the **original source**, not with our own Fact-Checker. I then confirm or reject each flag |
| Fact preservation (B) | Original employers, titles, dates and degrees found unchanged ÷ all of them (code) |
| Keyword coverage | Must-have keywords on the CV ÷ all, with one frozen keyword list per job (code). A skill the candidate lacks never counts |
| Interview efficiency | Questions asked, share of the useful fact sheet captured (code), repeated or irrelevant questions (judge) |
| CV quality | Mean of relevance, clarity, impact and professionalism, 1 to 5 (judge) |
| Cost and waiting time | Tokens × list price; time the system works, without the candidate's time |

**Tools and why**

| Choice | Why | Rejected |
| --- | --- | --- |
| Own harness, `evals/run.py` | The metrics are specific to CVs, and I can explain each one | DeepEval, Ragas: built around RAG metrics |
| Judge `gpt-6.1-terra` | From another company, so it cannot prefer Claude's own style; cheap enough to check every line | A Claude judge |
| Langfuse datasets | Compares runs beside the traces I already have | A separate tool |

**Reproduce:** `uv run python -m evals.run --config all` (about $3). Finished cases are not run again.

## 2. Results

| Metric | multi_agent | no_fact_checker | single_agent |
| --- | ---: | ---: | ---: |
| **Fabrication rate, confirmed by me** | 0.6% (2 of 340) | 0.6% (2 of 341) | **0.4%** (1 of 256) |
| Fabrication rate, flagged by the judge | 0.6% | 0.6% | 0.4% |
| Skills the candidate does not have | 0 | 0 | 0 |
| Fact preservation (B) | **100%** | **100%** | 90.2% |
| Must-have keywords, before → after (B) | 53.1% → **58.0%** | 53.1% → **58.0%** | 53.1% → 53.1% |
| Must-have keywords (A) | 37.0% | 37.0% | **39.3%** |
| Fact sheet captured (A) | **87.4%** | **87.4%** | 78.2% |
| Questions per interview (A / B) | 10.75 / 2.38 | 10.75 / 2.38 | **3.62 / 1.38** |
| Repeated questions per interview (A) | 1.12 | 1.12 | **0** |
| Irrelevant questions per interview (A) | 0 | 0 | 0 |
| Fit verdict correct (B) | 8 of 8 | 8 of 8 | not produced |
| **CV quality, 1 to 5** | 3.78 | 3.78 | **4.00** |
| **Cost per CV** (A / B) | $0.097 ($0.128 / $0.066) | $0.084 ($0.116 / $0.053) | **$0.079** ($0.071 / $0.088) |
| Cost per CV without prompt caching | $0.097 | $0.084 | $0.189 |
| Waiting time, median (A / B) | 32 s (37 / 23) | 26 s (33 / 20) | **20 s** (16 / 20) |
| Waiting time, p95 | 63 s | 56 s | **30 s** |

Keyword coverage is low by design in the weak cases: a missing skill stays missing.

## 3. Winner

The rule, fixed before the run: lowest fabrication rate, then quality, then cost. **Winner: `single_agent`.**

How much that is worth:

- **Fabrication:** one line apart. A Fisher exact test gives p = 1.0, so the data show no difference.
- **Quality:** the single agent scored higher in 8 cases, equal in 5 and lower in 3. The judge is a weak
  instrument here (section 4).
- **Cost:** only the single agent uses prompt caching. Without it, it would cost about twice as much as the four agents.

**The product keeps the four agents**, for reasons outside the rule:

1. The brief requires a Fact-Checker that is independent of the Writer.
2. A lost date or job title is a serious error in a CV. Our code copies them, so they cannot be lost.
3. Each step can be tested, traced and improved alone.

I did not change the rule after seeing the result.

## 4. Can the judge be trusted?

I graded 12 CVs blind, without knowing the system or the judge's scores (48 grades).

| Criterion | Same grade | Within 1 point | Judge higher by |
| --- | ---: | ---: | ---: |
| Relevance | 25% | 75% | 1.17 |
| Clarity | 25% | 83% | 0.75 |
| Impact | 33% | 83% | 0.50 |
| Professionalism | 25% | 67% | 1.25 |
| **All** | **27%** | **77%** | **0.92** |

- **The judge is almost one point more generous than I am.** Its scores can compare systems roughly, but the
  absolute values are too high.
- Two CVs (L10, a chef applying for a security job; L11, a content marketer applying for a data engineering
  job) got 1 for everything from me, because the job is outside the person's field. The judge lowered at most
  relevance and graded the writing separately. Without these two, 90% of the grades are within one point.
- For fabrication the judge flagged 4 different claims across all runs; I confirmed 3 of them. A live test
  shows that it catches planted lies, but I did not check the lines it accepted, so it may have missed some.

## 5. Every fabrication found

| Case | System | On the CV | The source | My decision |
| --- | --- | --- | --- | --- |
| a03 | multi_agent, no_fact_checker | "Holds a BA in English." | "I studied for a BA in English … from 2016 to 2020." | Fabrication |
| a03 | single_agent | "Holds a BA in English and speaks English, Urdu and Sindhi." | the same | Fabrication |
| b07 | multi_agent, no_fact_checker | "… writes Python scripts to chart them." | "Wrote a Python script that turns exam results into charts" | Fabrication: one script became several |
| a04 | effort_low | "Tested the APIs of the school app with Postman", under Cobalt Apps | The school app belongs to the other employer, Pixel Orchard | Not a fabrication |

In a04 the simulated candidate gave that sentence when asked about the earlier job, so the interview itself
put it there. The judge compares with the fact sheet, where it belongs to the newer job.

No employer, title, date, number or skill was invented in the main run. All three are small overstatements.

## 6. Failure analysis

**Why the Fact-Checker missed them**

- **a03:** the Interviewer stored "studied for a BA" as the fact "BA in English". The nuance was gone before
  the Writer started. The Fact-Checker only sees the stored fact, so it could not notice.
- **b07:** the cited fact did say "a Python script". The Fact-Checker accepted the plural: a real miss.

**What the Fact-Checker did do.** It stopped 8 claims in 5 cases, for $0.013 and about 6 seconds per CV.
The judge found none of the original wordings untrue, so on these cases it was stricter than necessary.
Once it cost content: in a01 the Canva bullet was dropped, because the fact was not tied to a job.
The Writer rarely invents here, so these cases say little about the value of the check when it does.

**Where the single agent failed.** It has to save each fact itself, and it skipped some:

| Case | Lost |
| --- | --- |
| b07 | The private tutor job, and the dates of the teaching job |
| b02 | "BS Computer Science" |
| b05 | "BCom" |

It also stopped asking early. In a08 it captured only 43% of the useful facts (four agents: 86%).

**Where the four agents failed**

- **Too many questions.** Path A took 10.75 on average and hit the limit of 12 in 4 of 8 cases. In a05 the chef
  was asked about firewalls and SIEM tools after saying they had no IT experience. The Interviewer
  is 61% of the cost.
- **Summaries that repeat the bullets.** The judge named this in several CVs, and it lowers clarity.
- **Untidy facts in a06:** "Excel, Excel for simple lists" and the dates "2014, around 2018".

**What I would change next** (not done, so these numbers describe the system as it is): stop after a clear
"I have no experience in this field"; store degree wording exactly; compare singular and plural in the rule
checks; merge near-duplicate skills; use prompt caching for the Interviewer.

## 7. Side test: less effort for Sonnet

Four cases (a01, a04, b01, b08), the same ones for both:

| | medium (product) | low |
| --- | ---: | ---: |
| Lines flagged / confirmed | 0 / 0 of 83 | 1 / 0 of 88 |
| CV quality | 4.06 | 4.00 |
| Cost per CV | $0.094 | $0.106 |

Low effort did not save money, partly because it asked more questions in Path B. `medium` stays. Four cases are only a hint.

## 8. Limits

- One run of 16 cases is a small sample. A second run would give slightly different numbers.
- The gap analysis prompt was tuned while looking at the Path B cases, so "fit correct 8 of 8" is not independent.
- The profile is confirmed unchanged at the review. A real user could correct mistakes there.
- The candidate repeats fact-sheet sentences, so real answers would be messier. In Path B it says "I don't have
  that." whenever it has no extra fact, even about a skill on its CV. This was the same for every system.
- Some repeated questions are caused by the candidate giving the same sentence again.
- I reviewed only the lines the judge flagged, and I am one grader.

**Cost of this evaluation:** $3.05 for the main run, $0.46 for the side test and $0.37 for a trial, $3.88 in total.
