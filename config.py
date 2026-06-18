"""
Central wiring. One place that reads your settings and hands back ready-to-use
objects, so the scripts stay short and you only change config in one spot.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

from vestio.llm.claude import ClaudeProvider
from vestio.emailsrc.local import LocalFileSource
from vestio.store.wardrobe import Wardrobe

load_dotenv()  # reads a .env file in the project root if present


def get_llm():
    """The brain. Defaults to Claude. Swap this line to change providers."""
    return ClaudeProvider()


def get_email_source():
    """
    The email input. Auto-detects: if Google credentials are present, uses live
    Gmail; otherwise falls back to the local sample folder so the tool still
    runs for testing. No manual file editing needed.
    """
    from pathlib import Path
    creds = os.environ.get("VESTIO_GOOGLE_CREDS", "credentials.json")
    token = "token.json"
    if Path(creds).exists() or Path(token).exists():
        from vestio.emailsrc.gmail import GmailSource
        return GmailSource(credentials_path=creds, token_path=token)

    folder = os.environ.get("VESTIO_SAMPLE_FOLDER", "samples")
    return LocalFileSource(folder)


def email_source_is_gmail() -> bool:
    """Whether live Gmail is wired up (for launcher messaging)."""
    from pathlib import Path
    creds = os.environ.get("VESTIO_GOOGLE_CREDS", "credentials.json")
    return Path(creds).exists() or Path("token.json").exists()


def get_wardrobe():
    """The closet store."""
    db = os.environ.get("VESTIO_DB", "wardrobe.db")
    return Wardrobe(db)


def get_suggestions():
    """The suggestions / taste store (same db file, separate table)."""
    from vestio.store.suggestions import Suggestions
    db = os.environ.get("VESTIO_DB", "wardrobe.db")
    return Suggestions(db)
