"""Wikipedia: search, summaries, full articles, and other language versions."""

import re
from urllib.parse import quote, urlsplit

from .api import MediaWikiAPI, WikiError, check_language, clean_url, strip_html

HEADING_RE = re.compile(r"^(={2,6}) *(.+?) *\1$", re.MULTILINE)


def _host(language: str) -> str:
    return f"{check_language(language)}.wikipedia.org"


def parse_sections(extract: str) -> list[dict]:
    """Split a plain-text extract (exsectionformat=wiki) into sections.

    The lead has heading None and level 1; "== H ==" is level 2, and so on.
    """
    sections = []
    pos = 0
    heading, level = None, 1
    for match in HEADING_RE.finditer(extract):
        sections.append({"heading": heading, "level": level, "text": extract[pos:match.start()].strip()})
        heading, level = match.group(2).strip(), len(match.group(1))
        pos = match.end()
    sections.append({"heading": heading, "level": level, "text": extract[pos:].strip()})
    if not sections[0]["text"] and sections[0]["heading"] is None:
        sections.pop(0)
    return sections


def select_section(sections: list[dict], name: str) -> list[dict]:
    """The named section (case-insensitive) and its subsections."""
    wanted = name.strip().lower()
    for i, sec in enumerate(sections):
        if sec["heading"] and sec["heading"].lower() == wanted:
            end = i + 1
            while end < len(sections) and sections[end]["level"] > sec["level"]:
                end += 1
            return sections[i:end]
    headings = [s["heading"] for s in sections if s["heading"]]
    raise WikiError(f"No section named '{name}'. Sections: {', '.join(headings)}.")


def truncate_sections(sections: list[dict], max_chars: int) -> tuple[list[dict], bool]:
    if max_chars <= 0:
        return sections, False
    out, used = [], 0
    for sec in sections:
        remaining = max_chars - used
        if remaining <= 0:
            return out, True
        if len(sec["text"]) > remaining:
            out.append({**sec, "text": sec["text"][:remaining].rstrip() + " …"})
            return out, True
        out.append(sec)
        used += len(sec["text"])
    return out, False


class WikipediaClient:
    def __init__(self, api: MediaWikiAPI | None = None):
        self.api = api or MediaWikiAPI()

    def _page(self, language: str, title: str, **params) -> tuple[dict, dict]:
        title = (title or "").strip()
        if not title:
            raise WikiError("A page title is required.")
        data = self.api.get(_host(language), action="query", titles=title, redirects=1, **params)
        query = data.get("query", {})
        pages = query.get("pages") or []
        if not pages:
            raise WikiError(f"No page returned for '{title}'.")
        page = pages[0]
        if page.get("invalid"):
            raise WikiError(page.get("invalidreason") or f"'{title}' is not a valid page title.")
        if page.get("missing"):
            raise WikiError(
                f"No {check_language(language)}.wikipedia.org article titled '{title}'. "
                "Use search_wikipedia to find the exact title."
            )
        return page, query

    @staticmethod
    def _base(page: dict, query: dict) -> dict:
        result = {
            "title": page["title"],
            "page_id": page.get("pageid"),
            "url": page.get("canonicalurl") or page.get("fullurl"),
            "description": page.get("description"),
            "language": page.get("pagelanguage"),
            "disambiguation": "disambiguation" in (page.get("pageprops") or {}),
        }
        redirects = query.get("redirects") or []
        if redirects:
            result["redirected_from"] = redirects[0]["from"]
        return result

    def search(self, query: str, language: str = "en", limit: int = 10, offset: int = 0) -> dict:
        query = (query or "").strip()
        if not query:
            raise WikiError("A search query is required.")
        lang = check_language(language)
        data = self.api.get(
            _host(lang), action="query", list="search", srsearch=query,
            srlimit=max(1, min(limit, 50)), sroffset=max(0, offset),
            srinfo="totalhits|suggestion", srprop="snippet|wordcount|timestamp",
        )
        q = data.get("query", {})
        info = q.get("searchinfo", {})
        results = [{
            "title": r["title"],
            "page_id": r.get("pageid"),
            "snippet": strip_html(r.get("snippet")),
            "word_count": r.get("wordcount"),
            "last_edited": r.get("timestamp"),
            "url": f"https://{lang}.wikipedia.org/wiki/{quote(r['title'].replace(' ', '_'), safe='()_,:')}",
        } for r in q.get("search", [])]
        return {
            "query": query,
            "language": lang,
            "total_hits": info.get("totalhits"),
            "suggestion": info.get("suggestion"),
            "results": results,
            "next_offset": (data.get("continue") or {}).get("sroffset"),
        }

    def summary(self, title: str, language: str = "en") -> dict:
        page, query = self._page(
            language, title, prop="extracts|description|pageprops|info|pageimages",
            explaintext=1, exintro=1, inprop="url", ppprop="disambiguation",
            piprop="thumbnail|original", pithumbsize=640,
        )
        result = self._base(page, query)
        result["summary"] = (page.get("extract") or "").strip()
        if page.get("thumbnail") or page.get("original"):
            result["image"] = {
                "thumbnail_url": clean_url((page.get("thumbnail") or {}).get("source")),
                "url": clean_url((page.get("original") or {}).get("source")),
            }
        return result

    def page(self, title: str, language: str = "en", section: str = "", max_chars: int = 20000) -> dict:
        page, query = self._page(
            language, title, prop="extracts|description|pageprops|info",
            explaintext=1, exsectionformat="wiki", inprop="url", ppprop="disambiguation",
        )
        all_sections = parse_sections(page.get("extract") or "")
        sections = select_section(all_sections, section) if section else all_sections
        sections, truncated = truncate_sections(sections, max_chars)
        result = self._base(page, query)
        result.update({
            "outline": [{"heading": s["heading"], "level": s["level"]} for s in all_sections if s["heading"]],
            "sections": sections,
            "truncated": truncated,
        })
        if truncated:
            result["note"] = "Content truncated; pass section= with a heading from outline, or raise max_chars."
        return result

    def languages(self, title: str, language: str = "en", target_language: str = "") -> dict:
        params = {"prop": "langlinks", "lllimit": "max", "llprop": "url|langname|autonym"}
        if target_language:
            params["lllang"] = target_language.strip()
        page, query = self._page(language, title, **params)
        versions = []
        for link in page.get("langlinks") or []:
            host = urlsplit(link.get("url", "")).hostname or ""
            versions.append({
                "language": link["lang"],
                # The subdomain to pass as language= (it differs from the
                # code for a few wikis, e.g. gsw -> als).
                "wiki": host.split(".")[0] if host.endswith(".wikipedia.org") else None,
                "name": link.get("langname"),
                "autonym": link.get("autonym"),
                "title": link.get("title"),
                "url": link.get("url"),
            })
        return {"title": page["title"], "language": check_language(language), "count": len(versions),
                "versions": versions}
