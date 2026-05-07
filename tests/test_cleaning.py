from french_campsites.cleaning import (
    canonicalize_website,
    compose_address,
    normalize_phone,
    normalize_text,
)


def test_normalize_text_preserves_french_accents() -> None:
    assert normalize_text("Cha\u0302teau de l'Étang") == "Château de l'Étang"


def test_canonicalize_website_adds_scheme_and_lowers_host() -> None:
    assert canonicalize_website(" WWW.Example.FR/camping/ ") == "https://example.fr/camping/"


def test_normalize_phone_formats_french_number_in_international_form() -> None:
    assert normalize_phone("02 99 40 12 34") == "+33299401234"


def test_compose_address_joins_non_empty_parts() -> None:
    address = compose_address(
        street_number="12",
        street="Rue du Château",
        locality="Saint-Malo",
        postal_code="35400",
    )
    assert address == "12 Rue du Château, 35400 Saint-Malo"
