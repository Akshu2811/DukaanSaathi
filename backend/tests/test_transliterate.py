import pytest

from app.modules.customers.transliterate import detect_script, is_latin, phonetic_key, propose_latin


@pytest.mark.parametrize(
    ("native", "latin"),
    [
        ("రమేష్", "Ramesh"),
        ("रमेश", "Ramesh"),
        ("కుమార్", "Kumar"),
        ("कुमार", "Kumar"),
        ("లక్ష్మి", "Lakshmi"),
        ("लक्ष्मी", "Lakshmi"),
        ("సీత", "Sita"),  # Telugu keeps the final vowel
        ("सीता", "Sita"),
        ("శ్రీనివాస్", "Srinivas"),
        ("श्रीनिवास", "Srinivas"),
        ("వెంకటేష్", "Venkatesh"),
        ("कृष्णा", "Krishna"),
        ("शंभु", "Shambhu"),  # anusvara before a labial becomes m
        ("ज़ाकिर", "Zakir"),  # nukta
        ("रमेश कुमार", "Ramesh Kumar"),
    ],
)
def test_proposals(native: str, latin: str) -> None:
    assert propose_latin(native) == latin


@pytest.mark.parametrize(
    ("text", "script"),
    [
        ("Ramesh", "latin"),
        ("D'Souza", "latin"),
        ("రమేష్", "telugu"),
        ("रमेश", "devanagari"),
        ("Ram రమ", "mixed"),
        ("...", "other"),
    ],
)
def test_detect_script(text: str, script: str) -> None:
    assert detect_script(text) == script


def test_is_latin() -> None:
    assert is_latin("Ramesh Kumar")
    assert not is_latin("రమేష్")


@pytest.mark.parametrize(
    ("a", "b"),
    [("Ramesh", "Rammesh"), ("Reddy", "Reddi"), ("Lakshmi", "Laxmi"), ("Ramesh", "रमेश"), ("Ramesh", "రమేష్")],
)
def test_phonetic_keys_group_similar_spellings(a: str, b: str) -> None:
    assert phonetic_key(a) == phonetic_key(b)


def test_phonetic_keys_keep_different_names_apart() -> None:
    assert phonetic_key("Ramesh") != phonetic_key("Suresh")
    assert phonetic_key("Anil") != phonetic_key("Sunil")
