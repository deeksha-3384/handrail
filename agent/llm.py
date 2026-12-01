"""Provider-neutral LLM interface.

There is deliberately no way to pass tools through this interface, so a model
reading untrusted email text can only return text.
"""

from typing import Protocol


class LLMError(Exception):
    """A provider call failed. Messages must not contain prompt or email text."""


class LLMClient(Protocol):
    def complete(self, *, system: str, user: str, temperature: float) -> str:
        """Return the model's text reply. Raise LLMError on failure."""
        ...
