"""Gemeinsame Regeln der Übersetzung, in allen Anwendungen gleich"""
import bilingual
import pytest


def test_every_change_makes_its_language_the_source():
    entry = bilingual.changed(None, "", "Das ist ein deutscher Satz.", "de", "Test")
    assert (entry["source"], entry["state"], entry["en"]) == ("de", "pending", "")
    entry |= {"en": "This is a German sentence.", "state": "translated"}
    assert bilingual.changed(entry, "", "This is a German sentence.", "en") is None           # nur gelesen und wieder gespeichert
    after = bilingual.changed(entry, "", "This is a better sentence.", "en", "Test")
    assert (after["source"], after["state"], after["de"]) == ("en", "pending", "Das ist ein deutscher Satz.")


@pytest.mark.parametrize("text, wanted", [("Lilian", False), ("F14 42", False), ("Drei Wörter reichen", True)])
def test_names_and_numbers_stay(text, wanted):
    assert bilingual.needs_translation(text) is wanted


def test_an_answer_that_loses_numbers_or_grows_wild_does_not_count():
    assert bilingual.translate(lambda _: "The customer runs servers.", "Der Kunde betreibt 120 Server.", "de") == ""
    assert bilingual.translate(lambda _: None, "Der Kunde betreibt 120 Server.", "de") is None
    assert bilingual.translate(lambda _: "<text>The customer runs 120 servers.</text>", "Der Kunde betreibt 120 Server.", "de") == "The customer runs 120 servers."
