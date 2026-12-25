"""Optional screening of candidate wording for exact-span occurrences."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Speaker-about-themselves openers. "We ..." is deliberately not flagged:
# collective proposals are voteable normative claims.
_FIRST_PERSON = re.compile(r"^(i\b|i'm\b|i’m\b|my\b)", re.IGNORECASE)
# First-person + opinion verb is framing around a claim (strippable by
# rewrite), not a statement about the speaker.
_OPINION_VERB = re.compile(
    r"^(i\s+(also\s+|really\s+|strongly\s+)?"
    r"(think|believe|feel|agree|disagree|support|oppose|wish|hope|want|"
    r"prefer|doubt|suspect|imagine|say)\b|i('|’)?\s*(don('|’)?t|do not)\s+think\b)",
    re.IGNORECASE,
)
_QUESTION = re.compile(r"\?\s*$")
_JUNK = re.compile(r"^(test(ing)?\b[\s\d!.]*$|hello\b|hi\b|asdf|qwer)", re.IGNORECASE)
_MARKUP = re.compile(r"<[a-z!/][^>]*>", re.IGNORECASE)
_META_REQUEST = re.compile(
    r"^please\s+(delete|ignore|remove|disregard)\b", re.IGNORECASE
)
# Unambiguous hedges from the spec; lowercase-only for may/might/could so
# sentence starts and the month escape. Deliberately overfires somewhat:
# hedge is a rewrite prompt ("commit the quantifier"), not an exclusion.
_HEDGE_MODAL = re.compile(r"\b(possibly|perhaps|maybe|arguably|may|might|could)\b")
_HEDGE_ATTRIBUTION = re.compile(
    r"\bsome (people )?(say|argue|claim)\b|\bit is said\b", re.IGNORECASE
)
# Sentence boundary: terminal punctuation followed by more content.
# Common abbreviations and decimals are guarded; leftovers are tolerable
# for a screen.
_ABBREV = re.compile(r"\b(e\.g|i\.e|etc|vs|mr|mrs|dr|st|u\.s|u\.k)\.$", re.IGNORECASE)
_BOUNDARY = re.compile(r"[.!?]+(?=\s+\S)")
_GERMANIC_STOPWORDS = frozenset(
    "der die das und ist nicht ich wir ein eine werden wird "
    "les des une est que dans pour el los una para por".split()
)


def _sentence_count(text: str) -> int:
    count = 1
    for match in _BOUNDARY.finditer(text):
        prefix = text[: match.end()].rstrip()
        if not _ABBREV.search(prefix):
            count += 1
    return count


@dataclass(frozen=True)
class HygieneReport:
    issues: tuple[str, ...]

    @property
    def clean(self) -> bool:
        return not self.issues


def screen(text: str) -> HygieneReport:
    """Issues, in decreasing severity:

    junk               test/greeting/markup noise, or too short to assert
    meta_request       messages to moderators, not propositions
    question           fails the negation test outright
    non_english        outside the English-only model stack
    self_description   speaker demographics/identity — polls the voter,
                       fails the stranger test as a public claim
    first_person_framing  "I think X" — claim X wrapped in the speaker
    multi_sentence     fails atomicity; split candidate
    because            reasoning inside the sentence; split into edge
    hedge              uncommitted quantifier; rewrite prompt
    too_long           over the 300-char soft limit
    """
    text = text.strip()
    issues: list[str] = []

    if (
        len(text) < 15
        or len(text.split()) < 3
        or _JUNK.match(text)
        or _MARKUP.search(text)
    ):
        issues.append("junk")
    if _META_REQUEST.match(text):
        issues.append("meta_request")
    if _QUESTION.search(text):
        issues.append("question")

    words = re.findall(r"[a-zäöüéèêàç]+", text.lower())
    if len(_GERMANIC_STOPWORDS.intersection(words)) >= 2:
        issues.append("non_english")

    if _FIRST_PERSON.match(text):
        if _OPINION_VERB.match(text):
            issues.append("first_person_framing")
        else:
            issues.append("self_description")

    if _sentence_count(text) > 1:
        issues.append("multi_sentence")
    if re.search(r"\bbecause\b", text, re.IGNORECASE):
        issues.append("because")
    if _HEDGE_MODAL.search(text) or _HEDGE_ATTRIBUTION.search(text):
        issues.append("hedge")
    if len(text) > 300:
        issues.append("too_long")

    return HygieneReport(issues=tuple(issues))


# Issue classes that disqualify a text from score rankings and walk cards
# entirely (vs. rewrite prompts, which stay visible while queued).
EXCLUDING = frozenset(
    {"junk", "meta_request", "question", "non_english", "self_description"}
)


def rankable(text: str) -> bool:
    return not EXCLUDING.intersection(screen(text).issues)
