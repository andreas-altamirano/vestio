#!/usr/bin/env python3
"""
Vestio launcher: the friendly front door.

Run this and you get a guided, numbered menu. No flags to memorize. First run
walks you through setup; after that it remembers your answers. Everything here
sits on top of the engine in vestio/ - this file just makes it pleasant to use.

    python vestio.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dotenv import load_dotenv

from config import (get_llm, get_wardrobe, get_suggestions, get_email_source,
                    email_source_is_gmail)
from vestio.settings import Settings
from vestio.extract.extractor import Extractor
from vestio.query.engine import QueryEngine
from vestio.analysis.location import assess_locations
from vestio.extract.schema import keep_for_gender

load_dotenv()


# ----------------------------- small helpers -----------------------------

def ask(prompt: str) -> str:
    return input(prompt).strip()

def ask_choice(prompt: str, options: list[str]) -> int:
    """Numbered choice. Returns the 1-based index the user picked."""
    print(prompt)
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        raw = ask(f"Enter 1-{len(options)}: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw)
        print("  (please type one of the numbers shown)")

def header():
    print("\n" + "=" * 44)
    print("  Vestio - your wardrobe assistant")
    print("=" * 44)


# ----------------------------- first-run setup -----------------------------

def ensure_api_key():
    """Make sure there's an Anthropic API key; offer to save one to .env."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    print("\nNo Anthropic API key found - that's the 'brain' Vestio uses.")
    print("Get one at https://console.anthropic.com/")
    key = ask("Paste your API key here: ")
    if key:
        # Append to .env so it persists.
        with open(".env", "a") as f:
            f.write(f"\nANTHROPIC_API_KEY={key}\n")
        os.environ["ANTHROPIC_API_KEY"] = key
        print("Saved. You won't be asked again.")

def gmail_status_note():
    if email_source_is_gmail():
        print("Gmail: connected (live).")
    else:
        print("Gmail: not connected yet - currently reading the sample emails in")
        print("  'samples/' so you can try the tool. To go live, drop your Google")
        print("  'credentials.json' in this folder (see vestio/emailsrc/gmail.py).")

def run_setup(settings: Settings):
    print("\nFirst-time setup. Two quick questions, then you're done for good.")
    ensure_api_key()

    if settings.get("gender") is None:
        pick = ask_choice("\nWhich baseline should I use?", ["Men's", "Women's"])
        settings.set("gender", "men" if pick == 1 else "women")

    if settings.get("lifestyle_mix") in (None, "balanced") and settings.get("_lifestyle_asked") is None:
        pick = ask_choice("\nHow does your week skew?",
                          ["Mostly casual", "Balanced", "Mostly formal/office"])
        settings.set("lifestyle_mix", ["mostly_casual", "balanced", "mostly_formal"][pick - 1])
        settings.set("_lifestyle_asked", True)

    if settings.get("cold_climate") is None:
        pick = ask_choice("\nDoes where you live have real cold seasons?",
                          ["Yes (cold winters)", "No (warm year-round)"])
        settings.set("cold_climate", pick == 1)

    gmail_status_note()
    print("\nSetup complete.\n")


# ----------------------------- location resolution -----------------------------

def resolve_location(settings: Settings, wardrobe) -> str | None:
    """
    Figure out where the user is from their delivery addresses. If it's already
    confirmed, use it. If there are several addresses, ASK rather than guess.
    """
    if settings.get("location"):
        return settings.get("location")

    picture = assess_locations(wardrobe.shipping_locations())
    if not picture.locations:
        return None  # no addresses on record; queries proceed without location

    if not picture.needs_confirmation:
        loc = picture.primary_guess["ship_to"]
        settings.set("location", loc)
        settings.set("country", picture.primary_guess.get("ship_country"))
        print(f"\n(Using your delivery location: {loc})")
        return loc

    # Ambiguous - confirm with the user.
    print("\nI see orders shipped to more than one place:")
    labels = [f"{l['ship_to']} - {l['items']} items" for l in picture.locations]
    labels.append("Somewhere else (type it in)")
    pick = ask_choice("Which is your current location for shopping suggestions?", labels)
    if pick <= len(picture.locations):
        chosen = picture.locations[pick - 1]
        settings.set("location", chosen["ship_to"])
        settings.set("country", chosen.get("ship_country"))
        return chosen["ship_to"]
    typed = ask("Type your city and country (e.g. 'Nairobi, Kenya'): ")
    settings.set("location", typed)
    return typed


# ----------------------------- menu actions -----------------------------

def action_ingest(wardrobe, user_gender):
    print("\nReading your emails and updating your wardrobe...")
    source = get_email_source()
    extractor = Extractor(get_llm())
    emails = source.fetch(limit=100)
    added = dupes = skipped = filtered = 0
    for em in emails:
        result = extractor.extract(em)
        if not result.is_clothing_order:
            skipped += 1
            continue
        for g in result.garments:
            if not keep_for_gender(g.target_gender, user_gender):
                filtered += 1
                continue  # not this person's (e.g. women's item, shared inbox)
            if wardrobe.add(g):
                added += 1
                print(f"  + {g.short()}")
            else:
                dupes += 1
    print(f"\nDone. Added {added}, skipped {dupes} duplicates, "
          f"filtered {filtered} not-yours, and {skipped} non-clothing emails.")

def action_summary(wardrobe):
    s = wardrobe.summary()
    print(f"\nYou have {s['total']} items.")
    print("By category:", s["by_category"])
    print("By color:", s["by_color_family"])

def action_gaps(engine, settings):
    print("\nAnalyzing what's missing...\n")
    print(engine.gaps(settings.get("gender"), settings.get("lifestyle_mix"),
                      bool(settings.get("cold_climate"))))

def action_discover(engine, settings, location):
    print("\nFinding new pieces you'd like...\n")
    print(engine.discover(settings.get("gender"), settings.get("lifestyle_mix"),
                          bool(settings.get("cold_climate")), location))

def action_similar(engine, settings, location):
    desc = ask("\nDescribe the item you like (e.g. 'tan waxed jacket, size M'): ")
    raw = ask("Max price? (press Enter to skip): ")
    max_price = float(raw) if raw.replace(".", "", 1).isdigit() else None
    print()
    print(engine.find_similar(desc, max_price, location=location))


# ----------------------------- main loop -----------------------------

def main():
    settings = Settings()
    header()
    if settings.is_first_run():
        run_setup(settings)

    wardrobe = get_wardrobe()
    engine = QueryEngine(get_llm(), wardrobe, get_suggestions())

    menu = [
        "Update my wardrobe from Gmail",
        "See what I own",
        "Find gaps in my wardrobe",
        "Discover new pieces I'd like",
        "Find something cheaper elsewhere",
        "Quit",
    ]

    while True:
        print()
        choice = ask_choice("What would you like to do?", menu)

        if choice == 1:
            action_ingest(wardrobe, settings.get("gender"))
        elif choice == 2:
            action_summary(wardrobe)
        elif choice == 3:
            action_gaps(engine, settings)
        elif choice == 4:
            location = resolve_location(settings, wardrobe)
            action_discover(engine, settings, location)
        elif choice == 5:
            location = resolve_location(settings, wardrobe)
            action_similar(engine, settings, location)
        elif choice == 6:
            print("\nBye.\n")
            break


if __name__ == "__main__":
    main()
