"""Regression cases for deterministic edits. No generation service required."""
import pytest

from backend.rewrite import suggest
from backend.rewrite.paraphraser import _messages, _rule_rewrite, STYLES


@pytest.mark.parametrize("style", STYLES)
def test_discourse_preserves_names_numbers_and_quotes(style):
    text = ("Moreover, it is worth noting that we conducted an analysis of 17 samples at the Detroit Grand Prix. "
            "The Bright Future Foundation used 24.5 GB of data. “Moreover, we do not use color.”")
    revised = _rule_rewrite(text, style, {})
    assert revised.startswith("We analyzed 17 samples at the Detroit Grand Prix.")
    assert "The Bright Future Foundation used 24.5 GB" in revised
    assert revised.endswith("“Moreover, we do not use color.”")
    assert _rule_rewrite("We do not use color.", style, {"whitelist": ["We do not use color"]}) == "We do not use color."


def test_sentence_merge_and_split():
    assert _rule_rewrite("We tested the system. We measured the results.", "concise", {}) == (
        "We tested the system and measured the results.")
    sentence = ("We collected measurements at ten locations around the edge of the city on Monday, "
                "and we recorded the results in a separate file for each location before leaving.")
    assert "Monday. We recorded" in _rule_rewrite(sentence, "technical", {})
    assert any(s["category"] == "Cadence" and s["replacement"] == ". We" for s in suggest(sentence))
    shopping = ("We bought a camera with a 50 mm lens, two batteries for the trip, several additional "
                "spare memory cards, and a matching bag for all of the items.")
    assert _rule_rewrite(shopping, "conversational", {}) == shopping


def test_compound_edits_preserve_offsets_and_voice():
    source = "😀 We conducted an evaluation of the plan. We made a decision to keep 50 units."
    advice = suggest(source)
    assert all(source[s["start"]:s["end"]] == s["original"] for s in advice)
    assert {"evaluated", "decided"}.issubset({s["replacement"] for s in advice})
    assert _rule_rewrite("An important detail.", "concise", {}) == "A key detail."
    assert _rule_rewrite("We have a dog.", "conversational", {}) == "We have a dog."
    voice = {"traits": ["Average 15.3 words per sentence", "About 1.4 contractions per 100 words"],
             "snippets": ["I saw a pair of ducks."], "whitelist": ["plan"]}
    prompts = [_messages(source, style, False, voice) for style in STYLES]
    assert len({messages[0]["content"] for messages in prompts}) == 5
    assert all("15.3" in messages[1]["content"] and "1.4 contractions" in messages[1]["content"]
               and "pair of ducks" in messages[1]["content"] for messages in prompts)
