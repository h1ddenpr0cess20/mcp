class VoiceError(Exception):
    """A user-facing error: bad input, missing profile, or a failed generation.

    Tools catch it and return ``{"error": str(exc)}`` instead of raising.
    """
