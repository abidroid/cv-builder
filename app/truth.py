"""Deterministic truth checks: plain code, no language model.

`contains_verbatim` proves that an extracted fact really stands in the CV or in
an answer. `check_claims` is the Fact-Checker's layer 1: it catches what can be
decided exactly (ids, numbers, names, ranks, skills, protected attributes, unsafe wording) and
leaves questions of meaning to layer 2, the model.

Known limit: an invented name that is the first word of a sentence looks like any
other capitalised first word, so layer 2 has to catch it.
"""

import re

from app.guardrails import find_unsafe_output
from app.schemas.checks import Verdict
from app.schemas.cv import Claim, CVDraft
from app.schemas.profile import HEADER_TYPES, CandidateProfile, Fact

# PDFs and models write the same dash or quote mark in different ways.
_SAME_CHARACTER = str.maketrans(
    {"–": "-", "—": "-", "‐": "-", "‑": "-", "−": "-", "’": "'", "‘": "'", "“": '"', "”": '"'}
)

# Digits with what changes their meaning: "$5", "5k", "5+" and "5%" are not "5".
_DIGITS = re.compile(
    r"([$€£₨]?)(\d+(?:[.,]\d+)*)(k\b|m\b|\+)?(\s*(?:%|per\s?cent\b))?", re.IGNORECASE
)
# "one" is missing on purpose: it is usually not a number ("one of the ...").
_NUMBER_WORDS = {
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "hundred": "100",
    "thousand": "1000",
    "million": "1000000",
    "dozens": "dozens",
    "hundreds": "hundreds",
    "thousands": "thousands",
    "millions": "millions",
    "halved": "half",
    "half": "half",
    "double": "double",
    "doubled": "double",
    "twice": "double",
    "triple": "triple",
    "tripled": "triple",
}

# Words that raise somebody's rank or standing; a changed job title needs one.
_RANK_WORDS = (
    "senior",
    "lead",
    "principal",
    "head",
    "chief",
    "director",
    "manager",
    "supervisor",
    "expert",
    "certified",
    "licensed",
    "award-winning",
)

# Personal details that do not belong on a CV unless the user gave them.
_PROTECTED = re.compile(
    r"\b(?:\d+[- ]years?[- ]old|aged \d+|date of birth|born (?:in|on)|married|unmarried|divorced"
    r"|widowed|marital status|religio(?:n|us)|muslim|christian|hindu|sikh|jewish|buddhist"
    r"|nationality|pregnant|male|female|disabled|photo(?:graph)? attached)\b",
    re.IGNORECASE,
)

# A CV sentence that says a degree was finished ...
_SAYS_FINISHED = re.compile(
    r"\b(?:holds?|holding|holder|graduated?|completed|finished|earned|obtained)\b", re.IGNORECASE
)
# ... needs an answer that says so too: "I finished", or "I have a BA" without "studied for".
_FINISHED = re.compile(
    r"\b(?:finished|completed|graduated?|earned|obtained|received|passed|got)\b", re.IGNORECASE
)
# The opposite mistake: "pursuing a BS" about somebody who finished it (case a02).
_SAYS_ONGOING = re.compile(
    r"\b(?:pursuing|(?:currently|now) studying|student (?:at|of|with))\b", re.IGNORECASE
)
_ONGOING = re.compile(r"\b(?:studying|pursuing|currently|student)\b", re.IGNORECASE)
_HAS = re.compile(r"\b(?:have|hold|did)\b", re.IGNORECASE)
_STUDIED = re.compile(r"\b(?:stud(?:y|ied|ying)|started|dropped|left)\b", re.IGNORECASE)
_NEGATION = re.compile(r"\b(?:not|never|without)\b|n['\u2019]t\b", re.IGNORECASE)

_MONTHS = frozenset(
    "January February March April May June July August September October November December".split()
)

_WORD = re.compile(r"[^\W\d_][\w+#]*(?:\.[^\W_][\w+#]*)*")


def normalise(text: str) -> str:
    """Remove differences that do not change meaning.

    Args:
        text: Any text.

    Returns:
        The text with single spaces, plain dashes and quotes, and lower case.
    """
    return " ".join(text.translate(_SAME_CHARACTER).split()).casefold()


def contains_verbatim(text: str, value: str) -> bool:
    """Check that ``value`` stands in ``text`` as whole words.

    Whole words matter: "Java" must not be proven by a line about "JavaScript".

    Args:
        text: The source, e.g. a CV line.
        value: What should be found in it.

    Returns:
        True if found, ignoring case, spacing and dash style. An empty value
        proves nothing, so it returns False.
    """
    needle = normalise(value)
    if not needle:
        return False
    # Not \b: that fails after a symbol, so "C++" would never be found. A "+" or
    # "#" after the value makes it another word: "C" is not proven by "C++".
    # The [.,] parts keep numbers whole: "5%" is not proven by "12.5%".
    pattern = rf"(?<!\w)(?<!\d[.,]){re.escape(needle)}(?![\w+#])(?![.,]\d)"
    return re.search(pattern, normalise(text)) is not None


def without_part(text: str, part: str) -> str:
    """Cut a known part off the start or the end of a text, with its separator.

    "Teacher, Greenfield School" without "Greenfield School" is "Teacher". Without a
    separator nothing is cut: "Google Ads Specialist" at Google is one title.

    Args:
        text: E.g. a job title that was read together with its employer.
        part: What does not belong to it.

    Returns:
        The rest in its original spelling, or the text unchanged.
    """
    # Each dash is replaced by one other character, so positions stay the same.
    plain = text.translate(_SAME_CHARACTER)
    words = r"\s+".join(re.escape(word) for word in part.translate(_SAME_CHARACTER).split())
    # A dash separates only between spaces: "Google-Ads" is one word.
    separator = r"\s*[,;|:•·()\[\]]\s*|\s+-\s+"
    at_end = rf"(?:{separator}|\s+at\s+)+{words}[)\]\s]*$"
    if words and (match := re.search(at_end, plain, re.IGNORECASE)):
        return text[: match.start()].strip()
    at_start = rf"^[(\[\s]*{words}(?:{separator})+"
    if words and (match := re.search(at_start, plain, re.IGNORECASE)):
        return text[match.end() :].strip()
    return text


def find_conflicts(profile: CandidateProfile) -> list[list[Fact]]:
    """Find jobs and courses with two different titles, employers, dates and so on.

    E.g. the CV says 2019 and the interview says 2020. Code must not pick one: only the
    person knows which is right. Tasks and skills are not compared, there may be many.

    Args:
        profile: The facts to check.

    Returns:
        One list per open question, holding the facts that disagree.
    """
    groups: dict[tuple[str, str], list[Fact]] = {}
    for fact in profile.facts:
        if fact.entry_id and fact.type in HEADER_TYPES:
            groups.setdefault((fact.entry_id, fact.type), []).append(fact)
    return [group for group in groups.values() if len({normalise(f.value) for f in group}) > 1]


def check_claims(draft: CVDraft, profile: CandidateProfile) -> list[Verdict]:
    """Run every layer 1 rule on every claim of a draft.

    Args:
        draft: The Writer's draft.
        profile: The facts the user confirmed.

    Returns:
        One verdict per claim, in the draft's order: ``supported`` (no rule
        broken; layer 2 still has to agree) or ``unsupported`` with the reasons.
    """
    facts = {fact.id: fact for fact in profile.facts}
    skill_ids = {claim.id for claim in draft.skills}
    entry_of = {claim.id: entry.entry_id for entry in draft.entries for claim in entry.bullets}

    verdicts = []
    for claim in draft.all_claims():
        problems = _find_claim_problems(
            claim, facts, entry_id=entry_of.get(claim.id), is_skill=claim.id in skill_ids
        )
        verdicts.append(
            Verdict(
                claim_id=claim.id,
                verdict="unsupported" if problems else "supported",
                reason=" ".join(problems) or "Passed all code checks.",
                layer="rules",
            )
        )
    return verdicts


def _find_claim_problems(
    claim: Claim, facts: dict[str, Fact], entry_id: str | None, is_skill: bool
) -> list[str]:
    """Check one claim against the facts it cites.

    Args:
        claim: The claim.
        facts: Every fact of the profile by id.
        entry_id: The job a bullet stands under; None outside the experience part.
        is_skill: Whether the claim is an item of the skills list.

    Returns:
        One sentence per broken rule; empty if the claim passes.
    """
    unknown = [fact_id for fact_id in claim.fact_ids if fact_id not in facts]
    if unknown:
        return [f"These facts do not exist: {', '.join(unknown)}."]

    cited = [facts[fact_id] for fact_id in claim.fact_ids]
    # The value, not the quote: the value is what the user confirmed at the review.
    source = "\n".join(fact.value for fact in cited)
    problems = find_unsafe_output(claim.text)

    if entry_id is not None:
        cited_entries = {fact.entry_id for fact in cited if fact.entry_id}
        if cited_entries != {entry_id}:
            problems.append(f"A bullet under {entry_id} must cite facts of {entry_id} only.")
    if is_skill and not any(contains_verbatim(fact.value, claim.text) for fact in cited):
        problems.append("A skill must be copied word for word from a cited fact.")

    if _SAYS_FINISHED.search(claim.text) and any(_may_be_unfinished(fact) for fact in cited):
        problems.append(
            "The person did not say that the degree was finished: name it without 'holds', "
            "'graduate' or 'completed'."
        )

    if _SAYS_ONGOING.search(claim.text) and any(_may_be_over(fact) for fact in cited):
        problems.append("The person did not say that they are still studying for the degree.")

    invented = {
        "Numbers": sorted(_numbers_in(claim.text) - _numbers_in(source)),
        "Names": [name for name in _names_in(claim.text) if not _is_named(source, name)],
        "Rank words": [
            word
            for word in _RANK_WORDS
            if contains_verbatim(claim.text, word) and not contains_verbatim(source, word)
        ],
        "Personal details": [
            match
            for match in _PROTECTED.findall(claim.text)
            if not contains_verbatim(source, match)
        ],
    }
    problems += [
        f"{kind} not in the cited facts: {', '.join(found)}."
        for kind, found in invented.items()
        if found
    ]
    return problems


def _may_be_unfinished(fact: Fact) -> bool:
    """Tell whether a degree from the interview was never called finished.

    A degree on an uploaded CV, or one the user confirmed by editing it, is not doubted.
    """
    if fact.type != "degree" or fact.source != "interview":
        return False
    if _NEGATION.search(fact.quote):
        return True
    has_it = _HAS.search(fact.quote) and not _STUDIED.search(fact.quote)
    return not (_FINISHED.search(fact.quote) or has_it)


def _may_be_over(fact: Fact) -> bool:
    """Tell whether a degree from the interview was never called still running."""
    return fact.type == "degree" and fact.source == "interview" and not _ONGOING.search(fact.quote)


def _numbers_in(text: str) -> set[str]:
    """Collect every quantity, so that "seven" equals "7" and "30 percent" equals "30%".

    Args:
        text: A claim or the cited facts.

    Returns:
        The quantities in one common spelling.
    """
    found = set()
    for currency, digits, suffix, percent in _DIGITS.findall(text):
        found.add(currency + digits.replace(",", "") + suffix.lower() + ("%" if percent else ""))
    words = re.findall(r"[a-z]+", text.lower())
    return found | {_NUMBER_WORDS[word] for word in words if word in _NUMBER_WORDS}


def _names_in(text: str) -> list[str]:
    """Collect the words that look like names: employers, products, titles.

    Args:
        text: A claim.

    Returns:
        Capitalised words inside a sentence. The first word of a sentence counts
        only if it has another capital ("SQL", "PowerPoint").
    """
    names = []
    for match in _WORD.finditer(text):
        word = match.group()
        if word == "I":  # cover letters are written in the first person
            continue
        before = text[: match.start()].rstrip()
        starts_sentence = not before or before[-1] in ".!?:"
        capitals_after_first = any(letter.isupper() for letter in word[1:])
        if capitals_after_first or (word[0].isupper() and not starts_sentence):
            names.append(word)
    return names


def _is_named(source: str, name: str) -> bool:
    """Check that the facts contain a name.

    "KPI" is accepted for "KPIs" and back, and "March" for "Mar", which is how most CVs
    write it: a letter spells months out.
    """
    forms = {name, name + "s", name.removesuffix("s")}
    if name in _MONTHS:
        forms |= {name[:3], name[:4]}
    return any(contains_verbatim(source, form) for form in forms)
