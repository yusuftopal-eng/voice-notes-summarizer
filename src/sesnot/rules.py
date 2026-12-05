"""
Offline summariser: no API key, no network, deterministic.

It cannot paraphrase. It picks the most central sentences as the summary and finds action items with
Turkish grammar cues — future tense in the first person (yapacağım, göndereceğiz), obligation (lazım,
gerekiyor, -malı/-meli), reminders (unutma, hatırlat) and a named person with a future verb
(Ahmet ... hazırlayacak) — plus the date expressions in `dates`.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime

from .dates import MONTHS, WEEKDAYS, find_dates, tr_lower
from .names import GIVEN_NAMES
from .summary import ActionItem, Summary

SENTENCE = re.compile(r"(?<=[.!?…])\s+|\n+")
WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")

FIRST_SINGULAR = re.compile(
    r"\w+(?:acağım|eceğim|acam|ecem|malıyım|meliyim)\b|\w+m[ae]m\s+(?:lazım|gerek)|\b(?:unutma|hatırlat)\w*"
)
FIRST_PLURAL = re.compile(r"\w+(?:acağız|eceğiz|malıyız|meliyiz)\b|\w+m[ae](?:mız|miz)\s+(?:lazım|gerek)|\bbiz\b")
FILLER = re.compile(r"^(?:(?:merhaba|selam|evet|tamam|şimdi|peki|bir de|ayrıca|bu arada)\b[,\s]*)+", re.I)
THIRD_FUTURE = re.compile(r"\w{2,}(?:acak|ecek)(?:lar|ler)?\b(?!\s+(?:olan|olarak|şey|iş|kişi))")
OBLIGATION = re.compile(
    r"\b(?:lazım|gerek(?:iyor|li|ecek)?|şart|zorunda\w*|unutma\w*|hatırlat\w*)\b|\w+(?:malı|meli)\w*\b"
)
MEETING = re.compile(r"\b(?:toplantı|görüşme|randevu|buluşma|sunum|demo)\w*")
DECISION = re.compile(
    r"\b(?:karar\s+verdik|karar\s+aldık|karar\w*|anlaştık|onaylandı|seçtik|tercih\s+ettik|vazgeçtik)\b"
)

STOPWORDS = set(
    """
    ve veya ile de da ki bu şu o bir için ama fakat çok daha en gibi olarak olan sonra önce kadar her şey ben sen
    biz siz onlar bunu şunu onu bana sana bize ne nasıl neden mi mı mu mü yani işte evet hayır tamam bence aslında
    sadece hem ya hep bütün tüm diye var yok
    """.split()
)
NOT_NAMES = {w.capitalize() for w in STOPWORDS} | {
    "Merhaba", "Selam", "Bugün", "Yarın", "Ayrıca", "Bir", "Toplantı", "Not", "Haftaya", "Saat",
    *(w.capitalize() for w in WEEKDAYS), *(m.capitalize() for m in MONTHS),
}  # fmt: skip


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.split(text.strip()) if len(s.strip()) > 2]


def _content_words(sentence: str) -> list[str]:
    return [w for w in (tr_lower(x) for x in WORD.findall(sentence)) if len(w) > 2 and w not in STOPWORDS]


def _owner(sentence: str, low: str) -> str | None:
    if FIRST_SINGULAR.search(low):
        return "ben"
    if FIRST_PLURAL.search(low):
        return "biz"
    for i, word in enumerate(WORD.findall(strip_filler(sentence))):
        name = word.split("'")[0]
        if not name[:1].isupper() or name in NOT_NAMES or "'" in word:
            continue  # "Ayşe'ye gönder": a suffixed name is the recipient, not the owner
        if i > 0 or name in GIVEN_NAMES:
            return name
    return None


def strip_filler(sentence: str) -> str:
    """Drop spoken openers ("Merhaba, ...", "Tamam, bir de ...") and re-capitalise."""
    rest = FILLER.sub("", sentence).strip()
    return rest[:1].upper() + rest[1:] if rest else sentence


def action_items(text: str, now: datetime) -> list[ActionItem]:
    items: list[ActionItem] = []
    for s in sentences(text):
        low = tr_lower(s)
        dates = find_dates(s, now)
        first_person = FIRST_SINGULAR.search(low) or re.search(r"\w+(?:acağız|eceğiz|malıyız|meliyiz)\b", low)
        named_future = THIRD_FUTURE.search(low) and _owner(s, low) not in (None, "ben", "biz")
        is_action = bool(first_person or OBLIGATION.search(low) or named_future)
        is_meeting = bool(MEETING.search(low) and dates)
        if not (is_action or is_meeting):
            continue
        due = dates[0] if dates else None
        items.append(ActionItem(
            task=strip_filler(s).rstrip("."),
            owner=_owner(s, low) if is_action else None,
            due=due.iso() if due else None,
            due_text=due.text if due else None,
        ))  # fmt: skip
    return items


def key_sentences(text: str, k: int = 3) -> list[str]:
    """The k sentences whose words recur most across the note (a TextRank-like centrality, without the graph)."""
    sents = sentences(text)
    if len(sents) <= k:
        return sents
    freq = Counter(w for s in sents for w in set(_content_words(s)))
    scored = []
    for i, s in enumerate(sents):
        words = _content_words(s)
        score = sum(freq[w] - 1 for w in words) / math.sqrt(len(words) or 1)
        scored.append((score, -i, s))
    top = sorted(scored, reverse=True)[:k]
    return [s for _, neg_i, s in sorted(top, key=lambda t: -t[1])]


def keywords(text: str, k: int = 4) -> list[str]:
    counts = Counter(
        w for w in _content_words(text) if len(w) > 3 and not w.endswith(("acak", "ecek", "acağım", "eceğim"))
    )
    return [w for w, c in counts.most_common(k) if c > 1]


class RuleSummarizer:
    engine = "rules"

    def summarize(self, transcript: str, recorded_at: datetime) -> Summary:
        sents = sentences(transcript)
        if not sents:
            return Summary(title="Boş not", bullets=[], engine=self.engine)
        words = strip_filler(sents[0]).rstrip(".!?").split()
        title = " ".join(words[:7]) + ("…" if len(words) > 7 else "")
        decisions = [s for s in sents if DECISION.search(tr_lower(s))]
        return Summary(
            title=title,
            bullets=key_sentences(transcript),
            action_items=action_items(transcript, recorded_at),
            decisions=decisions,
            tags=keywords(transcript),
            engine=self.engine,
        )
