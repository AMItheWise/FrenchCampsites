from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from french_campsites.pipeline import run_pipeline


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        report_path = run_pipeline(
            sample=bool(args.sample),
            output_path=Path(args.output),
            cache_dir=Path(args.cache_dir),
            osm_mode=args.osm_mode,
            excel_bom=bool(args.excel_bom),
            config_path=Path(args.config),
        )
        print(f"Wrote CSV: {Path(args.output)}")
        print(f"Wrote report: {report_path}")
        return 0
    parser.print_help()
    return 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="french-campsites",
        description="Collect and clean French campsite and motorhome stopover records.",
    )
    subparsers = parser.add_subparsers(dest="command")
    run_parser = subparsers.add_parser("run", help="Run the collection and cleaning pipeline.")
    run_parser.add_argument("--sample", action="store_true", help="Run a small end-to-end sample.")
    run_parser.add_argument(
        "--output",
        default="outputs/french_campsites.csv",
        help="CSV output path.",
    )
    run_parser.add_argument(
        "--osm-mode",
        choices=("auto", "pbf", "overpass"),
        default="auto",
        help="OSM full-run strategy.",
    )
    run_parser.add_argument(
        "--cache-dir",
        default="data/cache",
        help="Cache directory for PBF files and geocoding responses.",
    )
    run_parser.add_argument(
        "--config",
        default="config/sources.yml",
        help="YAML source configuration path.",
    )
    bom_group = run_parser.add_mutually_exclusive_group()
    bom_group.add_argument("--excel-bom", action="store_true", help="Write UTF-8 with BOM.")
    bom_group.add_argument(
        "--no-excel-bom",
        action="store_false",
        dest="excel_bom",
        help="Write UTF-8 without BOM.",
    )
    run_parser.set_defaults(excel_bom=False)
    return parser
