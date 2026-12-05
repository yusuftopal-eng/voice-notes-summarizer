"""
Turkish date and time expressions, resolved against the moment a note was recorded.

    "yarın saat 10'da"        -> tomorrow 10:00
    "cuma gününe kadar"       -> the coming Friday
    "haftaya salı"            -> Tuesday of next week
    "ay sonuna kadar"         -> last day of this month
    "15 Aralık" / "15.12"     -> 15 December (next year if that date has passed)
    "iki hafta içinde"        -> +14 days
    "saat üç buçukta"         -> 15:30 (afternoon assumed for 1-6 o'clock, see `_hour`)

Whisper writes numbers as digits ("10'da") most of the time but not always ("onda"), so both are handled.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

WEEKDAYS = ["pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar"]
MONTHS = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]
NUMBERS = {
    "bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10,
    "on bir": 11, "on iki": 12, "on beş": 15, "yirmi": 20, "otuz": 30,
}  # fmt: skip

_num_words = "|".join(sorted(NUMBERS, key=len, reverse=True))
NUM = rf"(?:\d{{1,2}}|{_num_words})"
# Case suffixes Turkish puts on dates and numbers: cuma-ya, 10'-da, on-da, ay-ın 15'-i-ne ...
SUF = r"(?:'?(?:s?[ıiuü]n[ae]|[yn][ıiuü]n[ae]|[yn]?[ae]|[dt][ae]n|[dt][ae]|[syn]?[ıiuü]|lar[ıi]|ler[ıi]))?"


def tr_lower(text: str) -> str:
    """Length-preserving Turkish lowercase (Python's lower() turns İ into two characters)."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def _num(word: str) -> int:
    return int(word) if word.isdigit() else NUMBERS[word]


@dataclass(frozen=True)
class DateMention:
    text: str
    start: int
    end: int
    day: date | None
    at: time | None

    def iso(self) -> str | None:
        if self.day and self.at:
            return datetime.combine(self.day, self.at).isoformat(timespec="minutes")
        return self.day.isoformat() if self.day else None


def _weekday_after(today: date, weekday: int, next_week: bool) -> date:
    if next_week:  # "haftaya salı": Tuesday of next calendar week
        monday = today - timedelta(days=today.weekday()) + timedelta(days=7)
        return monday + timedelta(days=weekday)
    ahead = (weekday - today.weekday()) % 7
    return today + timedelta(days=ahead or 7)  # said on a Friday, "cuma" means next Friday


def _future(today: date, month: int, day: int, year: int | None) -> date | None:
    try:
        if year:
            return date(year, month, day)
        candidate = date(today.year, month, day)
        return candidate if candidate >= today else date(today.year + 1, month, day)
    except ValueError:
        return None


_DAY_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:bugün|bu\s+gün)\w*"), "today"),
    (re.compile(r"\byarın\w*"), "tomorrow"),
    (re.compile(r"\b(?:öbür\s*gün|öbürsü\s*gün)\w*"), "day_after"),
    (
        re.compile(
            rf"\b(?P<next>(?:haftaya|gelecek\s+hafta|önümüzdeki\s+hafta)\s+)?(?P<wd>{'|'.join(WEEKDAYS)}){SUF}"
            r"(?:\s+gün(?:ü|üne|ünden|e))?(?!\w)"
        ),
        "weekday",
    ),
    (re.compile(r"\b(?:haftaya|gelecek\s+hafta|önümüzdeki\s+hafta)\w*"), "next_week"),
    (re.compile(r"\bhafta\s*sonu\w*"), "weekend"),
    (re.compile(r"\bay\s*sonu\w*"), "month_end"),
    (re.compile(rf"\bayın\s+(?P<d>{NUM}){SUF}(?!\w)"), "day_of_month"),
    (
        re.compile(rf"\b(?P<d>\d{{1,2}}|{_num_words})\s+(?P<m>{'|'.join(MONTHS)})(?:'\w+|\w*)(?:\s+(?P<y>20\d\d))?"),
        "day_month",
    ),
    (re.compile(r"(?<![\d:.])(?P<d>\d{1,2})[./](?P<m>\d{1,2})(?:[./](?P<y>20\d\d))?(?![\d:])"), "numeric"),
    (re.compile(rf"\b(?P<n>{NUM}|birkaç)\s+(?P<u>gün|hafta|ay)\s+(?:sonra|içinde|içerisinde)"), "relative"),
]

_TIME = re.compile(rf"\bsaat\s+(?P<h>{NUM})(?:[:.](?P<m>\d{{2}}))?(?P<half>\s+buçuk)?{SUF}(?!\w)")
_AFTERNOON = re.compile(r"öğleden\s+sonra|akşam|gece")


def _hour(raw: str, afternoon: bool) -> int:
    hour = _num(raw)
    if afternoon and hour < 12:
        return hour + 12
    # Spoken "saat 3" in a work context is 15:00 far more often than 03:00.
    return hour + 12 if 1 <= hour <= 6 else hour


def find_dates(text: str, now: datetime) -> list[DateMention]:
    low = tr_lower(text)
    today = now.date()
    found: list[DateMention] = []
    taken: list[range] = []

    def overlaps(a: int, b: int) -> bool:
        return any(a < r.stop and r.start < b for r in taken)

    for pattern, kind in _DAY_PATTERNS:
        for m in pattern.finditer(low):
            if overlaps(m.start(), m.end()):
                continue
            g = m.groupdict()
            day: date | None = None
            if kind == "today":
                day = today
            elif kind == "tomorrow":
                day = today + timedelta(days=1)
            elif kind == "day_after":
                day = today + timedelta(days=2)
            elif kind == "weekday":
                day = _weekday_after(today, WEEKDAYS.index(g["wd"]), bool(g["next"]))
            elif kind == "next_week":
                day = today + timedelta(days=7)
            elif kind == "weekend":
                day = today + timedelta(days=(5 - today.weekday()) % 7)
            elif kind == "month_end":
                day = today.replace(day=calendar.monthrange(today.year, today.month)[1])
            elif kind == "day_of_month":
                d = _num(g["d"])
                day = _future(today, today.month, d, None) if d >= today.day else None
                if day is None:
                    nxt = today.replace(day=1) + timedelta(days=32)
                    day = _future(nxt, nxt.month, d, nxt.year)
            elif kind == "day_month":
                day = _future(today, MONTHS.index(g["m"]) + 1, _num(g["d"]), int(g["y"]) if g["y"] else None)
            elif kind == "numeric":
                if re.search(r"saat\s*$", low[: m.start()]):
                    continue  # "saat 10.30" is a time
                day = _future(today, int(g["m"]), int(g["d"]), int(g["y"]) if g["y"] else None)
            elif kind == "relative":
                n = 3 if g["n"] == "birkaç" else _num(g["n"])
                days = {"gün": 1, "hafta": 7, "ay": 30}[g["u"]] * n
                day = today + timedelta(days=days)
            if day is None:
                continue
            taken.append(range(m.start(), m.end()))
            found.append(DateMention(text[m.start() : m.end()].strip(), m.start(), m.end(), day, None))

    afternoon = bool(_AFTERNOON.search(low))
    for m in _TIME.finditer(low):
        hour = _hour(m["h"], afternoon)
        minute = int(m["m"]) if m["m"] else 30 if m["half"] else 0
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            continue
        at = time(hour, minute)
        # Attach the time to the closest preceding/following date in the same text, else today.
        near = min(found, key=lambda d: abs(d.start - m.start()), default=None)
        if near is not None:
            found[found.index(near)] = DateMention(
                text[min(near.start, m.start()) : max(near.end, m.end())].strip(),
                min(near.start, m.start()), max(near.end, m.end()), near.day, at,
            )  # fmt: skip
        else:
            day = today if at > now.time() else today + timedelta(days=1)
            found.append(DateMention(text[m.start() : m.end()].strip(), m.start(), m.end(), day, at))
    return sorted(found, key=lambda d: d.start)
