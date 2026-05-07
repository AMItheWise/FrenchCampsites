from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from french_campsites.models import FINAL_COLUMNS, CleanRecord


def write_csv(records: Iterable[CleanRecord], output_path: Path, *, excel_bom: bool) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    encoding = "utf-8-sig" if excel_bom else "utf-8"
    with output_path.open("w", encoding=encoding, newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FINAL_COLUMNS)
        writer.writeheader()
        for record in records:
            writer.writerow(record.to_csv_row())
