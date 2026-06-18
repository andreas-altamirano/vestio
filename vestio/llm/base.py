"""
The swappable-brain interface.

This is what makes the project model-agnostic. Every model provider (Claude
today, a local model tomorrow) implements this same small interface. The rest
of the code only ever talks to `LLMProvider` and never knows or cares which
model is behind it.

If you want to add support for a different model later, you write one new file
that subclasses LLMProvider. You don't touch anything else.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Anything that can take a prompt and return text. That's the whole contract."""

    @abstractmethod
    def complete(self, system: str, user: str, max_tokens: int = 2000) -> str:
        """
        Send a system instruction + user message, get back the model's text reply.

        Args:
            system: high-level instructions ("you are an extraction engine...")
            user:   the actual content (the email body, the query, etc.)
            max_tokens: ceiling on the reply length

        Returns:
            The model's text response as a plain string.
        """
        raise NotImplementedError

    @abstractmethod
    def supports_web_search(self) -> bool:
        """
        Does this provider have live web search? Used by the recommendation
        layer to decide whether it can do "find this cheaper elsewhere" queries
        that need current store/price data.
        """
        raise NotImplementedError
