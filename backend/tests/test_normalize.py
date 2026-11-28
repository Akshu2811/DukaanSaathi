import pytest

from app.core.errors import DomainError
from app.modules.customers.normalize import normalize_mobile, normalize_name_key, validate_name


@pytest.mark.parametrize("raw", ["Ramesh", "  RAMESH ", "ramesh.", "Ra-mesh", "ＲＡＭＥＳＨ"])
def test_name_key_ignores_case_spacing_punctuation_and_width(raw: str) -> None:
    assert normalize_name_key(raw) == "ramesh"


def test_name_key_collapses_inner_whitespace() -> None:
    assert normalize_name_key("Sai   Kumar") == normalize_name_key("sai kumar") == "sai kumar"


def test_name_key_does_not_transliterate_or_guess() -> None:
    # Exact matching only: other scripts and near-spellings stay different keys.
    assert normalize_name_key("रमेश") != normalize_name_key("Ramesh")
    assert normalize_name_key("రమేష్") != normalize_name_key("Ramesh")
    assert normalize_name_key("Rames") != normalize_name_key("Ramesh")


def test_indic_names_keep_their_combining_marks() -> None:
    assert normalize_name_key("  రమేష్ ") == "రమేష్"
    assert normalize_name_key("रमेश") == "रमेश"


@pytest.mark.parametrize("bad", ["", "   ", "...", "Ramesh2", "R@mesh", "x" * 51])
def test_invalid_names_rejected(bad: str) -> None:
    with pytest.raises(DomainError):
        validate_name(bad, "first_name")


def test_valid_name_is_cleaned_for_display() -> None:
    assert validate_name("  D'Souza   Jr. ", "last_name") == "D'Souza Jr."


@pytest.mark.parametrize(
    "raw",
    [
        "9876543210",
        "98765 43210",
        "98765-43210",
        "+91 98765 43210",
        "+91-9876543210",
        "919876543210",
        "09876543210",
        "(98765) 43210",
        "९८७६५४३२१०",  # Devanagari digits
        "౯౮౭౬౫౪౩౨౧౦",  # Telugu digits
    ],
)
def test_mobile_formats_normalize_to_ten_digits(raw: str) -> None:
    assert normalize_mobile(raw) == "9876543210"


@pytest.mark.parametrize("bad", ["12345", "1234567890", "5876543210", "98765432101", "abc", "+"])
def test_invalid_mobiles_rejected(bad: str) -> None:
    with pytest.raises(DomainError) as exc:
        normalize_mobile(bad)
    assert exc.value.code == "INVALID_MOBILE"
