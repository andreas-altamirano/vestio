#!/usr/bin/env python3
"""
Query: ask things of your wardrobe.

Examples (persona values shown - supply your own at runtime, nothing is stored
in code):
    python scripts/query.py summary
    python scripts/query.py gaps --gender men --lifestyle balanced --cold-climate --notes "office 2 days, casual otherwise"
    python scripts/query.py color --family white
    python scripts/query.py discover --gender men --lifestyle balanced --cold-climate
    python scripts/query.py similar --desc "tan waxed trucker jacket, size M" --max-price 120
    python scripts/query.py feedback --id 3 --vote up
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import get_llm, get_wardrobe, get_suggestions  # noqa: E402
from vestio.query.engine import QueryEngine  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Query your wardrobe.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("summary", help="Counts by category and color family.")

    p_gaps = sub.add_parser("gaps", help="What's missing vs the baseline.")
    p_gaps.add_argument("--gender", default="men", help="men | women (picks baseline)")
    p_gaps.add_argument("--lifestyle", default="balanced",
                        choices=["mostly_casual", "balanced", "mostly_formal"])
    p_gaps.add_argument("--cold-climate", action="store_true",
                        help="Set if your location has real cold seasons.")
    p_gaps.add_argument("--notes", default="", help="Free-text lifestyle context.")

    p_color = sub.add_parser("color", help="Analyze one color line.")
    p_color.add_argument("--family", required=True, help="e.g. white, black, blue, brown")

    p_disc = sub.add_parser("discover", help="New pieces from brands you like, not duplicates.")
    p_disc.add_argument("--gender", default="men")
    p_disc.add_argument("--lifestyle", default="balanced",
                        choices=["mostly_casual", "balanced", "mostly_formal"])
    p_disc.add_argument("--cold-climate", action="store_true")

    p_sim = sub.add_parser("similar", help="Find similar items elsewhere, cheaper.")
    p_sim.add_argument("--desc", required=True)
    p_sim.add_argument("--max-price", type=float, default=None)
    p_sim.add_argument("--size", default=None, help="Your usual size, for sizing flags.")

    p_fb = sub.add_parser("feedback", help="Thumb a saved suggestion up or down.")
    p_fb.add_argument("--id", type=int, required=True)
    p_fb.add_argument("--vote", required=True, choices=["up", "down"])

    args = parser.parse_args()

    wardrobe = get_wardrobe()
    suggestions = get_suggestions()
    engine = QueryEngine(get_llm(), wardrobe, suggestions)

    if args.cmd == "summary":
        print(json.dumps(wardrobe.summary(), indent=2))
    elif args.cmd == "gaps":
        print(engine.gaps(args.gender, args.lifestyle, args.cold_climate, args.notes))
    elif args.cmd == "color":
        print(engine.color_line(args.family))
    elif args.cmd == "discover":
        print(engine.discover(args.gender, args.lifestyle, args.cold_climate))
    elif args.cmd == "similar":
        print(engine.find_similar(args.desc, args.max_price, args.size))
    elif args.cmd == "feedback":
        ok = suggestions.set_feedback(args.id, args.vote)
        print(f"recorded {args.vote} for suggestion {args.id}" if ok
              else f"no suggestion with id {args.id}")


if __name__ == "__main__":
    main()
