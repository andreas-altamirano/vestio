"""
Read emails from a folder of saved files. No OAuth, no API keys, no setup.

This is your testing on-ramp. To use it:
  1. In Gmail (or any mail client), open a clothing order confirmation.
  2. Save it / forward it to yourself and save as .eml, OR just copy the
     email body into a .txt or .html file.
  3. Drop those files into the samples/ folder.
  4. Run the ingest script pointed at that folder.

Supports .eml (full raw email), .html, and .txt. For .eml it parses the
real headers; for .html/.txt it makes reasonable guesses and you can pass
metadata in the filename if you want (not required).
"""

from __future__ import annotations

import email
import re
from email import policy
from pathlib import Path

from bs4 import BeautifulSoup

from .base import EmailSource, RawEmail


def _html_to_text(html: str) -> str:
    """Strip HTML tags down to readable text. Receipts are mostly HTML."""
    soup = BeautifulSoup(html, "html.parser")
    # Drop script/style noise.
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    # Collapse runs of blank lines.
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


class LocalFileSource(EmailSource):
    def __init__(self, folder: str):
        self.folder = Path(folder)

    def fetch(self, limit: int = 50, query: str | None = None) -> list[RawEmail]:
        if not self.folder.exists():
            raise FileNotFoundError(f"Sample folder not found: {self.folder}")

        out: list[RawEmail] = []
        files = sorted(
            p for p in self.folder.iterdir()
            if p.suffix.lower() in {".eml", ".html", ".htm", ".txt"}
        )

        for path in files[:limit]:
            out.append(self._read_file(path))
        return out

    def _read_file(self, path: Path) -> RawEmail:
        if path.suffix.lower() == ".eml":
            return self._read_eml(path)

        raw = path.read_text(encoding="utf-8", errors="ignore")
        body = _html_to_text(raw) if path.suffix.lower() in {".html", ".htm"} else raw
        return RawEmail(
            id=path.name,
            subject=path.stem,            # use filename as a stand-in subject
            sender="unknown@local",
            date="",                      # extractor will infer from body
            body=body,
        )

    def _read_eml(self, path: Path) -> RawEmail:
        msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)

        # Pull the best body part we can find.
        body = ""
        if msg.is_multipart():
            # Prefer plain text, fall back to HTML-stripped.
            plain = msg.get_body(preferencelist=("plain",))
            html = msg.get_body(preferencelist=("html",))
            if plain:
                body = plain.get_content()
            elif html:
                body = _html_to_text(html.get_content())
        else:
            content = msg.get_content()
            body = _html_to_text(content) if msg.get_content_type() == "text/html" else content

        return RawEmail(
            id=path.name,
            subject=str(msg.get("subject", "")),
            sender=str(msg.get("from", "")),
            date=str(msg.get("date", "")),
            body=body,
        )
