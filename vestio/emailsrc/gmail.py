"""
Read live from Gmail via the Google API.

This is the "real" source for everyday use, but it needs a one-time OAuth
setup. Here's the honest walkthrough (do this once):

  1. Go to https://console.cloud.google.com/ and create a project.
  2. Enable the "Gmail API" for that project.
  3. Under "APIs & Services > Credentials", create an OAuth client ID of type
     "Desktop app". Download the JSON and save it as `credentials.json` in the
     project root.
  4. The first time you run ingest with this source, a browser window opens
     asking you to authorize read-only access to your Gmail. After you
     approve, a `token.json` is saved so you won't be asked again.

Scope is read-only (gmail.readonly): this code can read your mail, never send,
delete, or modify it.

Requires:
    pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib
"""

from __future__ import annotations

import base64
from pathlib import Path

from .base import EmailSource, RawEmail
from .local import _html_to_text

# Read-only. We never request write access.
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


class GmailSource(EmailSource):
    def __init__(
        self,
        credentials_path: str = "credentials.json",
        token_path: str = "token.json",
    ):
        # Imports are inside __init__ so that someone using only LocalFileSource
        # doesn't need the Google libraries installed at all.
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        creds = None
        if Path(token_path).exists():
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
                creds = flow.run_local_server(port=0)
            Path(token_path).write_text(creds.to_json())

        self.service = build("gmail", "v1", credentials=creds)

    def fetch(self, limit: int = 50, query: str | None = None) -> list[RawEmail]:
        # A good default Gmail search to narrow to likely receipts, limited to
        # the last 2 years so it doesn't crawl a decade of history.
        gmail_query = query or (
            'newer_than:2y '
            'subject:(order OR receipt OR confirmation OR shipped) '
            '(clothing OR apparel OR size OR sweater OR shirt OR shoes)'
        )

        listing = (
            self.service.users()
            .messages()
            .list(userId="me", q=gmail_query, maxResults=limit)
            .execute()
        )
        messages = listing.get("messages", [])

        out: list[RawEmail] = []
        for ref in messages:
            full = (
                self.service.users()
                .messages()
                .get(userId="me", id=ref["id"], format="full")
                .execute()
            )
            out.append(self._parse(full))
        return out

    def _parse(self, msg: dict) -> RawEmail:
        headers = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}
        body = self._extract_body(msg["payload"])
        return RawEmail(
            id=msg["id"],
            subject=headers.get("subject", ""),
            sender=headers.get("from", ""),
            date=headers.get("date", ""),
            body=body,
        )

    def _extract_body(self, payload: dict) -> str:
        """Walk the MIME tree and pull out the best text we can."""
        # Simple case: body is right here.
        data = payload.get("body", {}).get("data")
        mime = payload.get("mimeType", "")
        if data:
            decoded = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            return _html_to_text(decoded) if "html" in mime else decoded

        # Multipart: recurse, preferring plain text.
        parts = payload.get("parts", [])
        plain, html = "", ""
        for part in parts:
            text = self._extract_body(part)
            if part.get("mimeType") == "text/plain":
                plain = text
            elif part.get("mimeType") == "text/html":
                html = text
            elif text:  # nested multipart
                plain = plain or text
        return plain or html
