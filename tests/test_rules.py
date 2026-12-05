from datetime import datetime

from sesnot.rules import RuleSummarizer, action_items, key_sentences, sentences, strip_filler

NOW = datetime(2026, 11, 30, 9, 0)
NOTE = (
    "Merhaba, yarın saat 10'da pazarlama ekibiyle toplantımız var. Ahmet sunumu cuma gününe kadar hazırlayacak. "
    "Bütçe onayını ay sonuna kadar almamız lazım. Yeni kampanyada sosyal medyaya ağırlık vermeye karar verdik. "
    "Ben de Ayşe'ye tasarımları haftaya salı göndereceğim. Kampanya bütçesi geçen yıldan yüzde on fazla olacak. "
    "Müşteri anketini unutma."
)


def by_task(items):
    return {i.task.split()[0]: i for i in items}


def test_action_items_owners_and_dates():
    items = by_task(action_items(NOTE, NOW))
    assert items["Ahmet"].owner == "Ahmet" and items["Ahmet"].due == "2026-12-04"
    assert items["Bütçe"].owner == "biz" and items["Bütçe"].due == "2026-11-30"
    assert items["Ben"].owner == "ben" and items["Ben"].due == "2026-12-08"
    assert items["Müşteri"].owner == "ben"
    assert items["Yarın"].due == "2026-12-01T10:00"  # a meeting with a time is listed, filler "Merhaba," removed


def test_statements_are_not_tasks():
    tasks = " ".join(i.task for i in action_items(NOTE, NOW))
    assert "Kampanya bütçesi" not in tasks  # future tense, but nobody has to do anything
    assert "karar verdik" not in tasks


def test_recipient_is_not_owner():
    (item,) = action_items("Raporu Zeynep'e yarın göndereceğim.", NOW)
    assert item.owner == "ben"


def test_summary_parts():
    s = RuleSummarizer().summarize(NOTE, NOW)
    assert s.title.startswith("Yarın saat 10'da")
    assert s.decisions == ["Yeni kampanyada sosyal medyaya ağırlık vermeye karar verdik."]
    assert len(s.bullets) == 3 and all(b in NOTE for b in s.bullets)
    assert "## Yapılacaklar" in s.markdown()


def test_helpers():
    assert sentences("Bir. İki!  Üç?\nDört") == ["Bir.", "İki!", "Üç?", "Dört"]
    assert strip_filler("tamam, bir de faturayı öde") == "Faturayı öde"
    assert key_sentences("Tek cümle.") == ["Tek cümle."]
    assert RuleSummarizer().summarize("", NOW).title == "Boş not"


def test_cli_reports_missing_files_without_a_traceback(capsys):
    from sesnot.cli import main

    assert main(["summarize", "missing.txt", "--rules"]) == 2
    assert "missing.txt" in capsys.readouterr().err
