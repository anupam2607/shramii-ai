class Conflict(Exception):
    """A stale or impossible state transition."""


class Missing(Exception):
    """Unknown entity."""
