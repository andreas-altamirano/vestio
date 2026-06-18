"""
The Claude implementation of the swappable brain.

This is the default provider. It uses Anthropic's official Python SDK. The only
Claude-specific knowledge in the whole codebase lives in this one file -
everything else just calls .complete() and doesn't know it's Claude.

Requires:
    pip install anthropic
    ANTHROPIC_API_KEY set in your environment (.env)
"""

from __future__ import annotations

import os

from anthropic import Anthropic

from .base import LLMProvider


class ClaudeProvider(LLMProvider):
    def __init__(self, model: str | None = None, api_key: str | None = None):
        # Falls back to env vars so you don't hardcode secrets.
        self.client = Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
        # Sonnet is the sensible default for extraction: fast, cheap, plenty smart
        # for reading receipts. Bump to an Opus model for the harder reasoning
        # queries if you want, via the VESTIO_MODEL env var.
        self.model = model or os.environ.get("VESTIO_MODEL", "claude-sonnet-4-6")

    def complete(self, system: str, user: str, max_tokens: int = 2000) -> str:
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        # The response content is a list of blocks; for plain text prompts
        # we just join the text blocks together.
        return "".join(
            block.text for block in resp.content if getattr(block, "type", None) == "text"
        )

    def supports_web_search(self) -> bool:
        return True
