from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Category = Literal["Camping", "Aire"]

FINAL_COLUMNS = [
    "Business Name",
    "Category",
    "Full Address",
    "City",
    "Postal Code",
    "Latitude",
    "Longitude",
    "Website URL",
    "Phone Number",
]


@dataclass(frozen=True)
class RawRecord:
    source: str
    source_id: str
    category: Category
    name: str
    latitude: float | None
    longitude: float | None
    full_address: str = ""
    street_number: str = ""
    street: str = ""
    city: str = ""
    postal_code: str = ""
    website: str = ""
    phone: str = ""
    is_dump_station: bool = False
    raw: dict[str, Any] = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class CleanRecord:
    business_name: str
    category: Category
    full_address: str
    city: str
    postal_code: str
    latitude: float
    longitude: float
    website_url: str
    phone_number: str
    source_ids: tuple[str, ...]
    is_dump_station: bool = False

    def to_csv_row(self) -> dict[str, str]:
        return {
            "Business Name": self.business_name,
            "Category": self.category,
            "Full Address": self.full_address,
            "City": self.city,
            "Postal Code": self.postal_code,
            "Latitude": f"{self.latitude:.7f}",
            "Longitude": f"{self.longitude:.7f}",
            "Website URL": self.website_url,
            "Phone Number": self.phone_number,
        }
