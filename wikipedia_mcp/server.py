import functools

from dotenv import load_dotenv
from fastmcp import FastMCP

from wikipedia_client import CommonsClient, MediaWikiAPI, WikiError, WikipediaClient

load_dotenv()

_api = MediaWikiAPI()
_wikipedia = WikipediaClient(_api)
_commons = CommonsClient(_api)

mcp = FastMCP("wikipedia")


def _errors_as_dict(fn):
    """Return {"error": ...} instead of raising into the client."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except WikiError as exc:
            return {"error": str(exc)}
    return wrapper


@mcp.tool
@_errors_as_dict
def search_wikipedia(query: str, language: str = "en", limit: int = 10, offset: int = 0) -> dict:
    """Search Wikipedia for articles matching a query.

    Use this to find the exact article title before calling
    `get_wikipedia_summary` or `get_wikipedia_page`.

    Args:
        query: Search terms.
        language: Wikipedia language edition, e.g. "en", "de", "ja", "es",
            "zh", "simple" (Simple English).
        limit: Number of results (1-50, default 10).
        offset: Result offset for paging; use next_offset from a previous call.

    Returns:
        dict with query, language, total_hits, suggestion (a spelling
        suggestion or null), results (title, page_id, snippet, word_count,
        last_edited, url), and next_offset (null on the last page).
    """
    return _wikipedia.search(query, language, limit, offset)


@mcp.tool
@_errors_as_dict
def get_wikipedia_summary(title: str, language: str = "en") -> dict:
    """Get the introduction of a Wikipedia article, its short description, and its main image.

    The quickest way to learn what a topic is. Redirects are followed. If
    disambiguation is true, the page lists several meanings: search again
    with a more specific title.

    Args:
        title: Article title, e.g. "Golden Gate Bridge" (case of the first
            letter doesn't matter).
        language: Wikipedia language edition, e.g. "en", "fr", "ja".

    Returns:
        dict with title, page_id, url, description, language,
        disambiguation, redirected_from (if redirected), summary, and
        image (thumbnail_url, url) when the article has one.
    """
    return _wikipedia.summary(title, language)


@mcp.tool
@_errors_as_dict
def get_wikipedia_page(title: str, language: str = "en", section: str = "", max_chars: int = 20000) -> dict:
    """Get the full plain text of a Wikipedia article, split into sections.

    Long articles are cut at max_chars; the outline always lists every
    heading, so you can then fetch just the part you need with section.

    Args:
        title: Article title.
        language: Wikipedia language edition, e.g. "en", "de", "ja".
        section: Optional heading (case-insensitive) to return only that
            section and its subsections, e.g. "History".
        max_chars: Maximum characters of text to return (0 for no limit).

    Returns:
        dict with title, page_id, url, description, language,
        disambiguation, outline (heading, level), sections (heading,
        level, text; the lead section has heading null), and truncated.
    """
    return _wikipedia.page(title, language, section, max_chars)


@mcp.tool
@_errors_as_dict
def get_wikipedia_languages(title: str, language: str = "en", target_language: str = "") -> dict:
    """List the other language editions that have an article on the same topic.

    Use this to read an article in another language: pass a version's
    wiki and title to `get_wikipedia_summary` or `get_wikipedia_page`.

    Args:
        title: Article title in the source language.
        language: Language edition the title is from.
        target_language: Optional language code to return just that version.

    Returns:
        dict with title, language, count, and versions (language, wiki,
        name, autonym, title, url). Use wiki, not language, as the
        language argument for follow-up calls.
    """
    return _wikipedia.languages(title, language, target_language)


@mcp.tool
@_errors_as_dict
def search_wikimedia_commons(query: str, media_type: str = "", limit: int = 10, offset: int = 0,
                             thumb_width: int = 640) -> dict:
    """Search Wikimedia Commons for freely licensed images, audio, and video.

    Every result includes its license and author. Most files require
    attribution when reused: credit the artist and name the license.

    Args:
        query: Search terms, e.g. "golden gate bridge fog".
        media_type: Optional filter: "image" (photos and other bitmaps),
            "drawing" (SVG and other vector graphics), "audio", or "video".
        limit: Number of results (1-50, default 10).
        offset: Result offset for paging; use next_offset from a previous call.
        thumb_width: Width in pixels of the thumbnail URL (default 640).

    Returns:
        dict with query, media_type, results (title, file_page, url,
        thumbnail_url, mime_type, size, width, height, description, artist,
        credit, license, license_url, attribution_required, date, and
        duration_seconds for audio/video), and next_offset.
    """
    return _commons.search(query, media_type, limit, offset, thumb_width)


@mcp.tool
@_errors_as_dict
def get_commons_file(title: str, thumb_width: int = 1280) -> dict:
    """Get details, license, and categories for one Wikimedia Commons file.

    Args:
        title: File title ("File:Example.jpg" or "Example.jpg") or its
            file page URL.
        thumb_width: Width in pixels of the thumbnail URL (default 1280).

    Returns:
        dict with the same fields as a search_wikimedia_commons result,
        plus categories (list of str).
    """
    return _commons.file(title, thumb_width)


if __name__ == "__main__":
    import sys
    if sys.stdin.isatty():
        mcp.run(transport="http", host="127.0.0.1", port=9120, path="/mcp")
    else:
        mcp.run()
