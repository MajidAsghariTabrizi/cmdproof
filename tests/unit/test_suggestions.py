from __future__ import annotations

from cmdproof.models import Confidence
from cmdproof.suggestions import closest_match, osa_distance, suggest_value


def test_osa_distance_basic() -> None:
    assert osa_distance("verbose", "verbose") == 0
    assert osa_distance("verbsoe", "verbose") == 1  # adjacent transposition
    assert osa_distance("instal", "install") == 1
    assert osa_distance("kitten", "sitting") == 3
    assert osa_distance("", "abc") == 3
    assert osa_distance("abc", "") == 3


def test_closest_option_typo() -> None:
    cands = ["--verbose", "--version", "--help"]
    suggestion, conf = closest_match("--verbsoe", cands, options=True)
    assert suggestion == "--verbose"
    assert conf == Confidence.HIGH


def test_closest_subcommand_typo() -> None:
    suggestion, conf = closest_match("comit", ["commit", "checkout", "status"])
    assert suggestion == "commit"
    assert conf == Confidence.HIGH


def test_no_suggestion_when_ambiguous() -> None:
    # equal distance to two candidates -> refuse to guess
    suggestion, conf = closest_match("ca", ["cat", "cap"])
    assert suggestion is None
    assert conf is None


def test_no_suggestion_for_unrelated_token() -> None:
    assert closest_match("--somethingelseentirely", ["--verbose"], options=True) == (None, None)


def test_short_option_typos_are_not_guessed() -> None:
    assert closest_match("-z", ["-x", "-y"], options=True) == (None, None)


def test_long_options_only_compare_with_long_options() -> None:
    assert closest_match("--verbse", ["-v"], options=True) == (None, None)


def test_value_suggestion() -> None:
    suggestion, conf = suggest_value("shrot", ["auto", "long", "short", "line", "native", "no"])
    assert suggestion == "short"
    assert conf == Confidence.HIGH
    assert suggest_value("completely-different", ["yes", "no"]) == (None, None)
