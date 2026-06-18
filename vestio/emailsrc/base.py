"""
The swappable email-input interface.

Same idea as the LLM layer: the rest of the code asks an `EmailSource` for
"give me some emails" and doesn't care whether they came from live Gmail, a
folder of saved files, or anything else you write later.

Two implementations ship with the project:
  - LocalFileSource: reads .eml / .html / .txt files from a folder.
        Zero setup. Use this to test the whole pipeline today.
  - GmailSource: reads live from Gmail via the Google API.
        Needs OAuth setup (the annoying part). Use once you're past testing.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class RawEmail:
    """A single email, reduced to just what the extractor needs."""
    id: str           # unique identifier (filename, or Gmail message id)
    subject: str
    sender: str       # the "from" address
    date: str         # raw date string; the extractor parses it
    body: str         # plain-text body (HTML stripped to text)


class EmailSource(ABC):
    @abstractmethod
    def fetch(self, limit: int = 50, query: str | None = None) -> list[RawEmail]:
        """
        Return up to `limit` emails.

        Args:
            limit: max number of emails to return.
            query: optional provider-specific search filter (e.g. a Gmail
                   search string like 'order confirmation'). Sources that
                   can't filter just ignore it.
        """
        raise NotImplementedError
