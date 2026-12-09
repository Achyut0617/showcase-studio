import pytest

from showcase.voice_capture.script import build_script, estimate_minutes, render_markdown


def test_consent_comes_first_with_name_and_date():
    lines = build_script("Achyut", "2026-12-09", ["Revivo"], minutes=2)
    assert lines[0].kind == "consent"
    assert "Achyut" in lines[0].text and "2026-12-09" in lines[0].text


def test_script_reaches_the_target_length_and_mixes_kinds():
    lines = build_script("A", "2026-12-09", ["Revivo", "NearbyConnect"], minutes=10)
    assert 9.5 <= estimate_minutes(lines) < 11
    kinds = {line.kind for line in lines}
    assert {"narration", "technical", "numbers", "mood", "free_talk"} <= kinds
    assert any("Revivo" in line.text for line in lines)
    assert any("NearbyConnect" in line.text for line in lines)
    assert [line.id for line in lines] == list(range(1, len(lines) + 1))


def test_no_line_repeats():
    texts = [line.text for line in build_script("A", "d", ["X", "Y", "Z"], minutes=60)]
    assert len(texts) == len(set(texts))


@pytest.mark.parametrize("lang,word", [("hi", "अनुमति"), ("mr", "परवानगी")])
def test_marathi_and_hindi_starter_sets(lang, word):
    lines = build_script("अच्युत", "2026-12-09", ["Revivo"], minutes=5, lang=lang)
    assert word in lines[0].text
    assert len(lines) > 3


def test_bad_inputs_are_refused():
    with pytest.raises(ValueError):
        build_script("A", "d", lang="fr")
    with pytest.raises(ValueError):
        build_script("  ", "d")


def test_markdown_puts_consent_first_and_has_the_rules():
    md = render_markdown(build_script("Achyut", "d", minutes=1), "Achyut")
    assert "1. My name is Achyut" in md and "(consent)" in md
    assert "showcase voice check" in md


def test_parts_continue_without_repeating():
    one = build_script("A", "d", ["Revivo", "NearbyConnect"], minutes=10, part=1)
    two = build_script("A", "d", ["Revivo", "NearbyConnect"], minutes=10, part=2)
    assert one[0].kind == two[0].kind == "consent"
    assert not {line.text for line in one[1:]} & {line.text for line in two[1:]}
    assert len(two) > 3


def test_markdown_marks_free_talk_lines():
    md = render_markdown(build_script("A", "d", minutes=10), "A")
    assert "just talk" in md


def test_hindi_script_is_long_enough_and_neutral():
    lines = build_script("आशा", "2026-12-09", ["Revivo"], minutes=99, lang="hi")
    assert estimate_minutes(lines, "hi") > 8
    assert not any("दिखाऊँगा" in line.text for line in lines)  # no masculine-only line


def test_marathi_script_is_long_enough():
    lines = build_script("अच्युत", "2026-12-09", ["Revivo"], minutes=99, lang="mr")
    assert estimate_minutes(lines, "mr") > 8
    assert len({line.text for line in lines}) == len(lines)
