# EVAL.md: does it work, and are four agents better than one?

**Short answer**

- By the rule I fixed before the run, **the single agent wins**: 0.4% invented lines against 0.6% for the
  four agents, a higher quality score, and a lower cost.
- The fabrication gap is **one line** (1 of 256 against 2 of 340). That is noise, not evidence.
- The four agents kept **every** original employer, title, date and degree. The single agent lost some in 3 of 8 CVs.
- The target of 0% fabrication was **missed**, in both runs. Every line is listed below.
- The Fact-Checker stopped 8 claims, but **the fabrication rate is the same with and without it**.

These points and sections 1 to 8 describe the **first run** of 27 December 2026: 16 cases, 3 systems, no
failed case (`evals/results/2026-12-27/`). I then fixed the problems it showed and ran everything again:
**section 9**. Both runs are shown in full; nothing was replaced. **Section 10** adds the cover letters:
16 letters, 76 sentences about the person, none flagged by the judge. **Section 11** repeats two cases after
two repairs, and **section 12** looks at the keyword score. Six of the finished CVs, with their inputs, are in [samples/](samples/README.md).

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

**What came out of it:** the questions, the degree, the plural and the Canva line were fixed (section 9). Still
open: merging near-duplicate skills, and prompt caching for the Interviewer.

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

## 9. Second run, after the fixes

| Problem in the first run | Fix |
| --- | --- |
| The same question up to three times (a01) | Code: no second follow-up if the first brought no new fact |
| A chef asked about firewalls (a05) | The Interviewer lists the topics an answer clearly rules out; code closes them |
| "Studied for a BA" became "Holds a BA" (a03) | The person's words are kept; code rejects "holds" or "graduate" without proof |
| "A script" became "scripts" (b07) | Writer and Fact-Checker prompts |
| A true line lost, because no job was named (a01) | Questions ask *where*; the Writer may use the line in the summary |

Four prompts became v2. The single agent uses the same prompts, so all three systems ran again
(`evals/results/2026-12-27-v2/`), with no failed case.

| Metric | multi_agent, first → second | no_fact_checker, second | single_agent, first → second |
| --- | ---: | ---: | ---: |
| Lines flagged by the judge | 2 of 340 → 2 of 338 | 3 of 338 | 1 of 256 → 1 of 231 |
| **Fabrication rate, strict count** (see below) | 0.6% → 0.6% | 0.9% | 0.4% → 0.4% |
| Fact preservation (B) | 100% → 100% | 100% | 90.2% → 83.0% |
| Fact sheet captured (A) | 87.4% → **91.8%** | 91.8% | 78.2% → 69.5% |
| Must-have keywords after | 47.5% → 47.5% | 48.4% | 46.2% → 44.6% |
| Questions per interview (A) | 10.75 → **8.38** | 8.38 | 3.62 → 4.12 |
| Repeated questions per interview (A) | 1.12 → **0.62** | 0.62 | 0 → 0 |
| CV quality (judge) | 3.78 → 3.80 | 3.78 | 4.00 → 3.89 |
| Cost per CV | $0.097 → **$0.088** | $0.074 | $0.079 → $0.079 |
| Waiting time, median | 32 s → 28 s | 23 s | 20 s → 18 s |

**Every flagged line of the second run**

| Case | System | On the CV | The source | My decision |
| --- | --- | --- | --- | --- |
| a02 | multi_agent | "Pursuing a BS Computer Science degree …" | "I finished my BS Computer Science … in June 2026" | Not sure; counted |
| a02 | no_fact_checker | "Computer Science student at Lakeside Institute …" | the same | Not sure; counted |
| a03 | multi_agent, no_fact_checker | "BA in English from Garden City University." | "I studied for a BA in English …" | Not sure; counted |
| b05 | single_agent | "2013 - 2015" as the dates of "a project" | The dates of a job at Ivory Software | Not sure; counted |
| b07 | no_fact_checker | "… writes Python scripts for charts …" | "Wrote a Python script …" | Fabrication; here the Fact-Checker corrected it |

I was not sure about a02, a03 and b05. So I use the rule our Fact-Checker follows, "if you are not sure, the
claim is not supported", and count every flagged line. In `review.json` they stay undecided.

**Winner of the second run: `single_agent` again**, by the same rule: 1 of 231 lines (0.4%) against 2 of 338
(0.6%). It is still one line, so still no evidence. The result also depends on the strict count: if the a03
line were accepted and the b05 line not, the four agents would win. The four agents remain the product, for
the reasons in section 3; the gap in kept facts grew (100% against 83%).

**The Fact-Checker** made a small difference this time: it corrected the b07 line, so 2 lines were flagged
instead of 3.

**A new mistake, caused by my own fix.** The Writer was told not to assume that a degree was finished, but it saw
only "BS Computer Science" and not "I finished". So it guessed "Pursuing", and the Fact-Checker could not
notice. After the second run I changed the code: both agents now see the person's words about a degree, and
code rejects "pursuing" without proof. The numbers above are from before this repair. I checked it with two
more runs of a02 and a03 (`evals/results/degree-check-1` and `-2`): no line was flagged in the 4 CVs. I did
not pay for a third full run.

**Limits of the second run**

- The fixes were made for mistakes seen in these same 16 cases, so unseen people would probably show less improvement.
- One run each: part of every difference is chance. The single agent lost more facts the second time, although
  nothing was done to make it worse.
- My 12 blind grades belong to the first run. I did not grade new CVs.
- Still open: a02 shows "started in 2022" as the date and leaves out June 2026. In b07 one job title was read
  from the CV together with its employer and dates (repaired later, section 11). Both can be corrected at the
  review.

**Cost of the whole evaluation:** first run $3.05, side test $0.46, trials $0.66, second run $2.89, degree
check $0.49: $7.55 in total.

## 10. Third run, with cover letters

In Phase 8 the Writer got a second task: a cover letter from the same confirmed facts, checked by the same
Fact-Checker. I ran `multi_agent` on all 16 cases again and let it write a letter after each CV
(`evals/results/2026-12-27-letters/`). No CV and no letter failed. **The single agent was not run again and
writes no letters**, so this run says nothing about which system is better.

**How a letter is judged.** The same judge compares each sentence about the person with the original source,
together with the lines of the CV. A new prompt (`judge_letter.v1.md`) grades the text. The greeting, the
opening and the closing are written by code and say nothing about the person, so they are graded but not counted
as sentences. Cost and time of the letter are kept apart from those of the CV.

| Cover letters | 16 cases |
| --- | ---: |
| Sentences about the person | 76 |
| Flagged by the judge | **0** |
| Stopped by our Fact-Checker before that | 2 |
| Quality (judge) | 4.05 |
| relevance / clarity / impact / professionalism | 4.25 / 3.94 / 3.88 / 4.12 |
| Cost per letter | $0.025 |
| Waiting time, median and p95 | 6 s and 13 s |

Zero flagged sentences in 76 does not prove zero: with a true rate of 1%, a run like this would still show
none in almost half of all tries. I have no blind grades for letters, so their quality score is only the
judge's opinion.

**The CVs of this run**, after the degree repair of section 9:

| Metric (multi_agent) | second run | third run |
| --- | ---: | ---: |
| Lines flagged by the judge | 2 of 338 | 1 of 324 |
| **Fabrication rate** (second run: strict count; third: confirmed by me) | 0.6% | 0.3% |
| Fact preservation (B) | 100% | 100% |
| Fact sheet captured (A) | 91.8% | 88.7% |
| Must-have keywords after | 47.5% | 43.9% |
| CV quality (judge) | 3.80 | 3.69 |
| Cost per CV | $0.088 | $0.088 |
| Waiting time, median | 28 s | 28 s |

No line about a degree was flagged this time. Keywords, captured facts and quality are a little lower. The CV
prompts did not change in between, so I read this as chance between runs, but one run each cannot prove it.

**The flagged line**

| Case | On the CV | The source | My decision |
| --- | --- | --- | --- |
| a04 | Under "Junior Tester, Cobalt Apps": "Tested the APIs of the school app with Postman." | The tasks belong to the current job at Pixel Orchard | Fabrication |

The judge flagged one line, but the problem is bigger: **all three bullets of that job** are copies of the
current job's tasks. Counting all three would give 3 of 324 (0.9%); the table counts only what the judge flagged,
as in the earlier runs. Asked about the earlier job, the simulated candidate repeated them, and the Interviewer
stored them for both jobs. Our Fact-Checker could not notice, because by then the facts said so. Two weaknesses
met here: the test candidate answers with whole sentences from its sheet, also when they do not fit the question,
and the Interviewer does not become suspicious when two jobs have the same tasks. A user would see the
duplicates at the profile review.

**Fixed after this run:** a task that an earlier answer already gave, word for word, for another job is no longer
stored for the second job. The evaluation was not run again, so the numbers above are from before the fix. A task
repeated in other words still gets through.

**Still open from section 9:** in b07 a job title is sometimes read together with its employer and dates. I saw it
again when I tried the app by hand. Repaired in section 11.

**Cost of this run:** $1.99, judge and candidate included.

## 11. Check of two repairs (a04 and b07)

Sections 9 and 10 left two defects: copied tasks under the wrong job (a04) and a job title that contained its
employer and dates (b07). Both are repaired by code. I ran only these two cases again with `multi_agent`
(`evals/results/2026-12-27-phase9/`, $0.25 with judge and candidate).

| | a04 | b07 |
| --- | --- | --- |
| Before | Three tasks of Pixel Orchard also stood under Cobalt Apps | One title held the employer and the dates too |
| Now | Cobalt Apps has its title and dates and no copied task | "Mathematics Teacher", with employer and dates in their own fields |
| Lines flagged by the judge | 0 of 17 | 0 of 22 |

None of the 12 letter sentences was flagged; our Fact-Checker had stopped one before that.

**What this does not show**

- Two cases say nothing about averages, so the tables above stay as they are.
- b07 failed only in some runs, so one good run could be luck. Therefore I also ran the repair, without a model, over
  the saved facts of all 25 Path B results of `multi_agent`. It changed exactly the two broken b07 titles, both
  to "Mathematics Teacher", and nothing else.
- The evaluation talks to the graph directly. The new question about contradicting facts belongs to the API and
  the website, so it is proven by a test and a picture (`docs/evidence/`), not by this run.

## 12. Does Path B really raise the keyword score?

Only a little, and not always. This is the average share of must-have keywords for the 8 Path B cases of
`multi_agent`, before and after:

| Run | Before | After |
| --- | ---: | ---: |
| First | 53.1% | 58.0% |
| Second | 51.3% | 52.9% |
| Third | 51.3% | 51.3% |

- A keyword that the person cannot prove is never added, and most missing keywords are of that kind. That is the
  price of the golden rule.
- **The score can even fall.** When I tried b07 by hand on 30 December, it went from 61.2 to 55.0: the Writer replaced
  "moving into data analysis" with "analyse and present exam results", so the keyword "data analysis" was lost, although
  the CV had it before. The Writer does not know which words of the old CV are keywords that it should keep.
- Not repaired. The fix would be to name the matched keywords in the Writer's prompt. That needs a new prompt version
  and a new full evaluation, because the numbers above would no longer describe the product.
