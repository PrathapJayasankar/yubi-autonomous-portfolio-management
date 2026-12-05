"""Command-line entry point for synthetic dataset generation."""

from __future__ import annotations

import argparse

from .generator import generate_all


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate approved synthetic client and market datasets")
    parser.add_argument("--data-dir", default="data", help="Output directory")
    parser.add_argument("--run-id", default="run-2026-12-05-v1", help="Stable run identifier")
    args = parser.parse_args()
    manifest = generate_all(args.data_dir, args.run_id)
    print(f"Generated datasets for run {manifest['run_id']} in {args.data_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
