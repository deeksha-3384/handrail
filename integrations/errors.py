"""Exceptions shared by the real and mock Google clients."""
from __future__ import annotations


class IntegrationError(Exception):
    """Base class for integration-layer errors."""


class NotFoundError(IntegrationError):
    """A message, draft or event does not exist."""


class EtagMismatch(IntegrationError):
    """Conditional update failed: the event changed since `expected_etag`."""

    def __init__(self, event_id, expected_etag, current_etag=None, current=None):
        super().__init__(
            f"Event {event_id} changed (expected etag {expected_etag}, "
            f"current {current_etag})."
        )
        self.event_id = event_id
        self.expected_etag = expected_etag
        self.current_etag = current_etag
        self.current = current  # current event dict (same shape as get_event) or None