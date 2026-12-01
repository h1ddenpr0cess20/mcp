import pytest

from tests.wiki_helpers import load, response
from wikipedia_client.api import WikiError
from wikipedia_client.wikipedia import parse_sections, select_section, truncate_sections


class TestSearch:
    def test_parses_results(self, wiki, session):
        session.queue(response(data=load("en_search")))
        result = wiki.search("python programming", limit=3)
        assert result["total_hits"] == 6118
        assert result["suggestion"] == "python programing"
        assert result["next_offset"] == 3
        first = result["results"][0]
        assert first["title"] == "Python (programming language)"
        assert first["url"] == "https://en.wikipedia.org/wiki/Python_(programming_language)"
        assert "<span" not in first["snippet"] and "Python supports multiple" in first["snippet"]
        params = session.last["params"]
        assert params["srsearch"] == "python programming" and params["srlimit"] == 3

    def test_other_language(self, wiki, session):
        session.queue(response(data=load("de_search")))
        result = wiki.search("Schwarzwald", language="de")
        assert session.last["url"] == "https://de.wikipedia.org/w/api.php"
        assert result["language"] == "de"
        assert all(r["url"].startswith("https://de.wikipedia.org/wiki/") for r in result["results"])

    def test_url_escapes_reserved_characters(self, wiki, session):
        session.queue(response(data={"query": {"search": [{"title": "What? #1"}]}}))
        url = wiki.search("x")["results"][0]["url"]
        assert url == "https://en.wikipedia.org/wiki/What%3F_%231"

    def test_clamps_limit_and_offset(self, wiki, session):
        session.queue(response(data={}))
        wiki.search("x", limit=500, offset=-3)
        assert session.last["params"]["srlimit"] == 50
        assert session.last["params"]["sroffset"] == 0

    def test_last_page_has_no_next_offset(self, wiki, session):
        session.queue(response(data={"query": {"search": []}}))
        assert wiki.search("x")["next_offset"] is None

    def test_requires_query(self, wiki):
        with pytest.raises(WikiError, match="query is required"):
            wiki.search("  ")


class TestSummary:
    def test_with_image(self, wiki, session):
        session.queue(response(data=load("en_pageimages")))
        result = wiki.summary("golden gate bridge")
        assert result["title"] == "Golden Gate Bridge"
        assert result["summary"].startswith("The San Francisco Golden Gate Bridge")
        assert result["disambiguation"] is False
        assert "utm_" not in result["image"]["thumbnail_url"]
        assert result["image"]["url"].startswith("https://upload.wikimedia.org/")

    def test_non_latin_language(self, wiki, session):
        session.queue(response(data=load("ja_intro")))
        result = wiki.summary("富士山", language="ja")
        assert session.last["url"] == "https://ja.wikipedia.org/w/api.php"
        assert result["description"] == "静岡県・山梨県にある山"
        assert result["language"] == "ja"
        assert "image" not in result

    def test_disambiguation(self, wiki, session):
        session.queue(response(data=load("en_disambig")))
        result = wiki.summary("Mercury")
        assert result["disambiguation"] is True
        assert "Mercury (planet)" in result["summary"]

    def test_missing_page(self, wiki, session):
        session.queue(response(data=load("en_missing")))
        with pytest.raises(WikiError, match="No en.wikipedia.org article titled .*search_wikipedia"):
            wiki.summary("Zzqxj nonexistent page 123")

    def test_invalid_title(self, wiki, session):
        session.queue(response(data=load("en_invalid")))
        with pytest.raises(WikiError, match="invalid characters"):
            wiki.summary("Bad[title]")

    def test_requires_title(self, wiki):
        with pytest.raises(WikiError, match="title is required"):
            wiki.summary("")

    def test_invalid_language_never_sends_a_request(self, wiki, session):
        with pytest.raises(WikiError, match="Invalid language"):
            wiki.summary("X", language="evil.com/")
        assert session.calls == []


class TestPage:
    def test_sections_outline_and_redirect(self, wiki, session):
        session.queue(response(data=load("en_page")))
        result = wiki.page("python language", max_chars=0)
        assert result["title"] == "Python (programming language)"
        assert result["redirected_from"] == "Python language"
        assert result["truncated"] is False
        lead = result["sections"][0]
        assert lead["heading"] is None and lead["level"] == 1
        assert lead["text"].startswith("Python is a high-level")
        outline = result["outline"]
        assert outline[0] == {"heading": "History", "level": 2}
        assert {"heading": "Enhancement Proposals", "level": 3} in outline
        assert outline[-1] == {"heading": "External links", "level": 2}
        assert len(result["sections"]) == len(outline) + 1

    def test_section_filter_includes_subsections(self, wiki, session):
        session.queue(response(data=load("en_page")))
        result = wiki.page("Python (programming language)", section="design philosophy and features")
        headings = [s["heading"] for s in result["sections"]]
        assert headings == ["Design philosophy and features", "Enhancement Proposals"]
        assert len(result["outline"]) > 2

    def test_unknown_section_lists_headings(self, wiki, session):
        session.queue(response(data=load("en_page")))
        with pytest.raises(WikiError, match="No section named 'Nope'. Sections: History, "):
            wiki.page("Python (programming language)", section="Nope")

    def test_truncation(self, wiki, session):
        session.queue(response(data=load("en_page")))
        result = wiki.page("Python (programming language)", max_chars=500)
        assert result["truncated"] is True
        assert sum(len(s["text"]) for s in result["sections"]) <= 502
        assert result["sections"][-1]["text"].endswith(" …")
        assert "note" in result


class TestSectionHelpers:
    def test_parse_without_lead(self):
        sections = parse_sections("== A ==\nalpha\n\n\n=== B ===\nbeta")
        assert sections == [
            {"heading": "A", "level": 2, "text": "alpha"},
            {"heading": "B", "level": 3, "text": "beta"},
        ]

    def test_parse_empty(self):
        assert parse_sections("") == []

    def test_equals_signs_inside_text_are_not_headings(self):
        sections = parse_sections("x == y is true\n== Real ==\nbody")
        assert [s["heading"] for s in sections] == [None, "Real"]

    def test_select_stops_at_same_level(self):
        secs = [{"heading": "A", "level": 2, "text": ""}, {"heading": "A1", "level": 3, "text": ""},
                {"heading": "B", "level": 2, "text": ""}]
        assert [s["heading"] for s in select_section(secs, "a")] == ["A", "A1"]

    def test_truncate_exact_fit_is_not_truncated(self):
        secs = [{"heading": None, "level": 1, "text": "abcde"}]
        assert truncate_sections(secs, 5) == (secs, False)


class TestLanguages:
    def test_versions_use_wiki_subdomain(self, wiki, session):
        session.queue(response(data=load("en_langlinks")))
        result = wiki.languages("Python (programming language)")
        by_lang = {v["language"]: v for v in result["versions"]}
        assert by_lang["gsw"]["wiki"] == "als"
        assert by_lang["ja"]["wiki"] == "ja"
        assert by_lang["de"]["title"] == "Python (Programmiersprache)"
        assert by_lang["ja"]["autonym"] == "日本語"
        assert result["count"] == len(result["versions"])
        assert "lllang" not in session.last["params"]

    def test_target_language(self, wiki, session):
        session.queue(response(data={"query": {"pages": [{"title": "Mount Fuji", "langlinks": []}]}}))
        wiki.languages("Mount Fuji", target_language="ja")
        assert session.last["params"]["lllang"] == "ja"
