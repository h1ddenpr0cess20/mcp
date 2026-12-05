import pytest
import requests

from tests.wiki_helpers import response
from wikipedia_client.api import MediaWikiAPI, WikiError, check_language, clean_url, strip_html


class TestCheckLanguage:
    @pytest.mark.parametrize("lang", ["en", "de", "ja", "zh", "als", "simple", "zh-yue", "be-tarask",
                                      "zh-classical", "zh-min-nan", " EN "])
    def test_valid(self, lang):
        assert check_language(lang) == lang.strip().lower()

    def test_empty_defaults_to_english(self):
        assert check_language("") == "en"

    @pytest.mark.parametrize("lang", ["english", "e", "en.evil.com", "evil.com/x", "en/../x", "en:80",
                                      "en wiki", "-en", "en-"])
    def test_rejects_anything_that_could_change_the_host(self, lang):
        with pytest.raises(WikiError, match="Invalid language"):
            check_language(lang)


class TestStripHtml:
    def test_strips_tags_and_unescapes(self):
        html = '<a href="//x">Daniel &amp; <b>Schwen</b></a>\n  (own   work)'
        assert strip_html(html) == "Daniel & Schwen (own work)"

    def test_none_and_empty(self):
        assert strip_html(None) is None
        assert strip_html("<span></span>") is None


class TestCleanUrl:
    def test_removes_only_utm_params(self):
        url = "https://upload.wikimedia.org/a.jpg?utm_source=x&utm_campaign=y&keep=1"
        assert clean_url(url) == "https://upload.wikimedia.org/a.jpg?keep=1"

    def test_no_query(self):
        assert clean_url("https://x.org/a.jpg") == "https://x.org/a.jpg"
        assert clean_url(None) is None


class TestGet:
    def test_adds_format_params_and_returns_json(self, api, session):
        session.queue(response(data={"query": {}}))
        assert api.get("en.wikipedia.org", action="query") == {"query": {}}
        assert session.last["url"] == "https://en.wikipedia.org/w/api.php"
        assert session.last["params"] == {"action": "query", "format": "json", "formatversion": "2"}
        assert session.last["timeout"] == 30

    def test_default_user_agent_and_no_auth(self, api, session):
        assert session.headers["User-Agent"].startswith("wikipedia-mcp/")
        assert "Authorization" not in session.headers

    def test_env_user_agent_and_token(self, monkeypatch, session):
        monkeypatch.setenv("WIKI_USER_AGENT", "my-bot/1.0 (me@example.org)")
        monkeypatch.setenv("WIKIMEDIA_ACCESS_TOKEN", "tok")
        MediaWikiAPI(session=session)
        assert session.headers["User-Agent"] == "my-bot/1.0 (me@example.org)"
        assert session.headers["Authorization"] == "Bearer tok"

    def test_retries_429_honoring_retry_after(self, api, session, mocker):
        sleep = mocker.patch("wikipedia_client.api.time.sleep")
        session.queue(response(429, headers={"Retry-After": "7"}), response(503), response(data={"ok": 1}))
        assert api.get("en.wikipedia.org") == {"ok": 1}
        assert [c.args[0] for c in sleep.call_args_list] == [7.0, 5.0]

    def test_gives_up_when_wait_would_exceed_budget(self, api, session, mocker):
        sleep = mocker.patch("wikipedia_client.api.time.sleep")
        session.queue(response(429, headers={"Retry-After": "40"}))
        with pytest.raises(WikiError, match="rate-limiting.*try again in 40s"):
            api.get("en.wikipedia.org")
        sleep.assert_not_called()

    def test_gives_up_after_max_retries(self, api, session):
        api.max_retries = 2
        session.queue(*[response(429, headers={"Retry-After": "1"})] * 3)
        with pytest.raises(WikiError, match="rate-limiting"):
            api.get("en.wikipedia.org")
        assert len(session.calls) == 3

    def test_bad_retry_after_header(self, api, session, mocker):
        sleep = mocker.patch("wikipedia_client.api.time.sleep")
        session.queue(response(429, headers={"Retry-After": "soon"}), response(data={}))
        api.get("en.wikipedia.org")
        assert sleep.call_args.args[0] == 5.0

    def test_api_error(self, api, session):
        session.queue(response(data={"error": {"code": "badvalue", "info": "Unrecognized value"}}))
        with pytest.raises(WikiError, match="API error: Unrecognized value"):
            api.get("en.wikipedia.org")

    def test_http_error(self, api, session):
        session.queue(response(404))
        with pytest.raises(WikiError, match="HTTP 404"):
            api.get("en.wikipedia.org")

    def test_non_json(self, api, session):
        session.queue(response(text="<html>"))
        with pytest.raises(WikiError, match="not JSON"):
            api.get("en.wikipedia.org")

    def test_timeout(self, api, session):
        session.queue(requests.Timeout())
        with pytest.raises(WikiError, match="did not respond within 30s"):
            api.get("en.wikipedia.org")

    def test_connection_error(self, api, session):
        session.queue(requests.ConnectionError("refused"))
        with pytest.raises(WikiError, match="Could not reach en.wikipedia.org"):
            api.get("en.wikipedia.org")
