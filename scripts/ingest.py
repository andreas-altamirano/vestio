#!/usr/bin/env python3
"""
Ingest: crawl emails -> extract garments -> store in the wardrobe.

Run this whenever you want to pull in new purchases.

    python scripts/ingest.py
    python scripts/ingest.py --limit 100

The pipeline:
    email source  ->  extractor (LLM)  ->  wardrobe (SQLite)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make the project importable when run as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import get_email_source, get_llm, get_wardrobe  # noqa: E402
from vestio.extract.extractor import Extractor  # noqa: E402
from vestio.extract.schema import keep_for_gender  # noqa: E402
from vestio.settings import Settings  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Ingest clothing purchases from email.")
    parser.add_argument("--limit", type=int, default=50, help="Max emails to read.")
    args = parser.parse_args()

    user_gender = Settings().get("gender") or "men"
    source = get_email_source()
    extractor = Extractor(get_llm())
    wardrobe = get_wardrobe()

    print("Fetching emails...")
    emails = source.fetch(limit=args.limit)
    print(f"  got {len(emails)} email(s)\n")

    added, skipped_dupes, not_clothing, filtered = 0, 0, 0, 0

    for em in emails:
        print(f"Reading: {em.subject[:60]!r}")
        result = extractor.extract(em)

        if not result.is_clothing_order:
            not_clothing += 1
            print("  -> not a clothing order, skipped")
            continue

        for g in result.garments:
            if not keep_for_gender(g.target_gender, user_gender):
                filtered += 1
                print(f"  ~ filtered (not yours): {g.short()}")
                continue
            if wardrobe.add(g):
                added += 1
                print(f"  + {g.short()}")
            else:
                skipped_dupes += 1
                print(f"  = already had: {g.short()}")

    print("\n--- done ---")
    print(f"added: {added} | duplicates: {skipped_dupes} | "
          f"filtered (not yours): {filtered} | non-clothing: {not_clothing}")
    print(f"\nWardrobe now: {wardrobe.summary()}")


if __name__ == "__main__":
    main()
