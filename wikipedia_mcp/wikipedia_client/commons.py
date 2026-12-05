"""Wikimedia Commons: search media files and read their license details."""

from urllib.parse import unquote, urlsplit

from .api import MediaWikiAPI, WikiError, clean_url, strip_html

HOST = "commons.wikimedia.org"

# Friendly names -> CirrusSearch filetype: values.
MEDIA_TYPES = {
    "image": "bitmap", "photo": "bitmap", "bitmap": "bitmap",
    "drawing": "drawing", "svg": "drawing", "vector": "drawing", "diagram": "drawing",
    "audio": "audio", "sound": "audio",
    "video": "video",
}

METADATA_FIELDS = ("ImageDescription|Artist|Credit|LicenseShortName|LicenseUrl|"
                   "AttributionRequired|UsageTerms|DateTimeOriginal|Restrictions")


def _file_title(title: str) -> str:
    """Accept 'File:X.jpg', 'X.jpg', or a Commons/Wikipedia file page URL."""
    title = (title or "").strip()
    if not title:
        raise WikiError("A file title is required, e.g. 'File:Example.jpg'.")
    if title.startswith(("http://", "https://")):
        path = unquote(urlsplit(title).path)
        if "/wiki/" not in path:
            raise WikiError("Pass a file page URL like https://commons.wikimedia.org/wiki/File:Example.jpg.")
        title = path.split("/wiki/", 1)[1]
    title = title.replace("_", " ")
    head, sep, rest = title.partition(":")
    if sep and head.strip().lower() in ("file", "image"):
        title = rest.strip()
    return f"File:{title}"


def _file(page: dict) -> dict:
    info = (page.get("imageinfo") or [{}])[0]
    meta = {k: v.get("value") for k, v in (info.get("extmetadata") or {}).items()}
    result = {
        "title": page["title"],
        "file_page": info.get("descriptionurl"),
        "url": clean_url(info.get("url")),
        "thumbnail_url": clean_url(info.get("thumburl")),
        "mime_type": info.get("mime"),
        "size": info.get("size"),
        "width": info.get("width") or None,
        "height": info.get("height") or None,
        "description": strip_html(meta.get("ImageDescription")),
        "artist": strip_html(meta.get("Artist")),
        "credit": strip_html(meta.get("Credit")),
        "license": strip_html(meta.get("LicenseShortName")),
        "license_url": meta.get("LicenseUrl"),
        "attribution_required": str(meta.get("AttributionRequired", "")).lower() == "true",
        "date": strip_html(meta.get("DateTimeOriginal")),
    }
    if info.get("duration"):
        result["duration_seconds"] = round(info["duration"], 2)
    if meta.get("Restrictions"):
        result["restrictions"] = strip_html(meta["Restrictions"])
    return result


class CommonsClient:
    def __init__(self, api: MediaWikiAPI | None = None):
        self.api = api or MediaWikiAPI()

    def search(self, query: str, media_type: str = "", limit: int = 10, offset: int = 0,
               thumb_width: int = 640) -> dict:
        query = (query or "").strip()
        if not query:
            raise WikiError("A search query is required.")
        search = query
        if media_type:
            filetype = MEDIA_TYPES.get(media_type.strip().lower())
            if not filetype:
                raise WikiError(f"Unknown media_type '{media_type}'. Use one of: image, drawing, audio, video.")
            search = f"filetype:{filetype} {query}"
        data = self.api.get(
            HOST, action="query", generator="search", gsrsearch=search, gsrnamespace=6,
            gsrlimit=max(1, min(limit, 50)), gsroffset=max(0, offset),
            prop="imageinfo", iiprop="url|size|mime|extmetadata", iiextmetadatafilter=METADATA_FIELDS,
            iiurlwidth=max(50, min(thumb_width, 3000)),
        )
        # Generator results come back unordered; "index" is the search rank.
        pages = sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
        return {
            "query": query,
            "media_type": media_type or None,
            "results": [_file(p) for p in pages],
            "next_offset": (data.get("continue") or {}).get("gsroffset"),
        }

    def file(self, title: str, thumb_width: int = 1280) -> dict:
        title = _file_title(title)
        data = self.api.get(
            HOST, action="query", titles=title, prop="imageinfo|categories",
            iiprop="url|size|mime|extmetadata", iiextmetadatafilter=METADATA_FIELDS,
            iiurlwidth=max(50, min(thumb_width, 3000)), clshow="!hidden", cllimit=50,
        )
        pages = data.get("query", {}).get("pages") or []
        if not pages or pages[0].get("invalid"):
            raise WikiError(f"'{title}' is not a valid file title.")
        page = pages[0]
        if page.get("missing") or not page.get("imageinfo"):
            raise WikiError(f"No file named '{title}' on Wikimedia Commons. Use search_wikimedia_commons.")
        result = _file(page)
        result["categories"] = [c["title"].split(":", 1)[-1] for c in page.get("categories") or []]
        return result
