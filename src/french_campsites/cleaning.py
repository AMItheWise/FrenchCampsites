from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

import phonenumbers

from french_campsites.models import CleanRecord, RawRecord

WHITESPACE_RE = re.compile(r"\s+")


def normalize_text(value: object | None) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", str(value))
    return WHITESPACE_RE.sub(" ", text).strip()


def canonicalize_website(value: object | None) -> str:
    website = normalize_text(value)
    if not website:
        return ""
    if "://" not in website:
        website = f"https://{website}"
    parsed = urlsplit(website)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path or ""
    if path == "/":
        path = ""
    return urlunsplit((scheme, netloc, path, parsed.query, ""))


def normalize_phone(value: object | None) -> str:
    phone = normalize_text(value)
    if not phone:
        return ""
    try:
        parsed = phonenumbers.parse(phone, "FR")
    except phonenumbers.NumberParseException:
        return re.sub(r"[^\d+]", "", phone)
    if not phonenumbers.is_possible_number(parsed):
        return re.sub(r"[^\d+]", "", phone)
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def compose_address(
    *,
    street_number: object | None = "",
    street: object | None = "",
    locality: object | None = "",
    postal_code: object | None = "",
) -> str:
    street_bits = [normalize_text(street_number), normalize_text(street)]
    street_line = " ".join(bit for bit in street_bits if bit)
    city_bits = [normalize_text(postal_code), normalize_text(locality)]
    city_line = " ".join(bit for bit in city_bits if bit)
    return ", ".join(bit for bit in [street_line, city_line] if bit)


def clean_raw_record(record: RawRecord) -> CleanRecord | None:
    if record.latitude is None or record.longitude is None:
        return None
    name = normalize_text(record.name)
    if not name:
        name = "Aire de services" if record.category == "Aire" else "Camping"
    full_address = normalize_text(record.full_address) or compose_address(
        street_number=record.street_number,
        street=record.street,
        locality=record.city,
        postal_code=record.postal_code,
    )
    return CleanRecord(
        business_name=name,
        category=record.category,
        full_address=full_address,
        city=normalize_text(record.city),
        postal_code=normalize_text(record.postal_code),
        latitude=float(record.latitude),
        longitude=float(record.longitude),
        website_url=canonicalize_website(record.website),
        phone_number=normalize_phone(record.phone),
        source_ids=(record.source_id,),
        is_dump_station=record.is_dump_station,
    )
