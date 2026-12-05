"""
Wikipedia client module: articles in any language edition, and Wikimedia Commons media.
"""

from .api import MediaWikiAPI, WikiError
from .commons import CommonsClient
from .wikipedia import WikipediaClient

__all__ = ["CommonsClient", "MediaWikiAPI", "WikiError", "WikipediaClient"]
