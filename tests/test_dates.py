from datetime import date, datetime, time

import pytest

from sesnot.dates import find_dates

MONDAY = datetime(2026, 11, 30, 9, 0)  # a Monday morning, last day of the month


def one(text: str, now: datetime = MONDAY):
    found = find_dates(text, now)
    assert len(found) == 1, found
    return found[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("bugün bitir", date(2026, 11, 30)),
        ("yarın ararım", date(2026, 12, 1)),
        ("öbür gün", date(2026, 12, 2)),
        ("cuma gününe kadar", date(2026, 12, 4)),
        ("cumaya kadar", date(2026, 12, 4)),
        ("perşembeden önce", date(2026, 12, 3)),
        ("pazartesi", date(2026, 12, 7)),  # said on a Monday: next Monday
        ("haftaya salı", date(2026, 12, 8)),
        ("gelecek hafta cuma", date(2026, 12, 11)),
        ("haftaya", date(2026, 12, 7)),
        ("hafta sonuna kadar", date(2026, 12, 5)),
        ("ay sonuna kadar", date(2026, 11, 30)),
        ("ayın 20'sine kadar", date(2026, 12, 20)),  # the 20th has passed this month
        ("ayın on beşine", date(2026, 12, 15)),
        ("15 Aralık'a kadar", date(2026, 12, 15)),
        ("3 ocak 2027", date(2027, 1, 3)),
        ("10 kasım", date(2027, 11, 10)),  # already passed this year
        ("05.12 tarihinde", date(2026, 12, 5)),
        ("iki hafta içinde", date(2026, 12, 14)),
        ("3 gün sonra", date(2026, 12, 3)),
    ],
)
def test_dates(text, expected):
    assert one(text).day == expected


@pytest.mark.parametrize(
    ("text", "day", "at"),
    [
        ("yarın saat 10'da", date(2026, 12, 1), time(10, 0)),
        ("saat 14:30'da", date(2026, 11, 30), time(14, 30)),
        ("saat onda", date(2026, 11, 30), time(10, 0)),
        ("saat üç buçukta", date(2026, 11, 30), time(15, 30)),
        ("öğleden sonra saat 2'de", date(2026, 11, 30), time(14, 0)),
        ("saat 8'de", date(2026, 12, 1), time(8, 0)),  # 08:00 has passed -> tomorrow
        ("cuma saat 11'de toplantı", date(2026, 12, 4), time(11, 0)),
    ],
)
def test_times(text, day, at):
    m = one(text)
    assert (m.day, m.at) == (day, at)


def test_words_that_only_look_like_dates_are_ignored():
    assert find_dates("pazarlama ekibi cumartesileri çalışmıyor diye cumhuriyet", MONDAY)[0].text == "cumartesileri"
    assert find_dates("pazarlama ve cumhuriyet", MONDAY) == []
    assert find_dates("saat 10.30'da", MONDAY)[0].at == time(10, 30)  # a time, not 10 March


def test_iso_and_capitals():
    m = one("YARIN SAAT 9'DA")
    assert m.iso() == "2026-12-01T09:00"
    assert one("İki hafta sonra").iso() == "2026-12-14"
