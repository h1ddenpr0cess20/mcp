class DesignError(Exception):
    """A user-facing error: bad input, an unknown part, or a failed operation.

    Tools catch it and return ``{"error": str(exc)}`` instead of raising.
    """
