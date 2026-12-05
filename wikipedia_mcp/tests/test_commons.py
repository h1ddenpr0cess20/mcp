import pytest

from tests.wiki_helpers import load, response
from wikipedia_client.api import WikiError
from wikipedia_client.commons import _file_title


class TestSearch:
    def test_results_sorted_by_rank_with_license(self, commons, session):
        session.queue(response(data=load("commons_search")))
        result = commons.search("golden gate bridge", media_type="image", limit=3)
        params = session.last["params"]
        assert session.last["url"] == "https://commons.wikimedia.org/w/api.php"
        assert params["gsrsearch"] == "filetype:bitmap golden gate bridge"
        assert params["gsrnamespace"] == 6
        titles = [r["title"] for r in result["results"]]
        assert titles[0] == "File:Golden Gate Bridge as seen from Marshall’s Beach, March 2018.jpg"
        splash = next(r for r in result["results"] if "splash" in r["title"])
        assert splash["artist"] == "Daniel Schwen"
        assert splash["license"] == "CC BY-SA 2.5"
        assert splash["license_url"] == "https://creativecommons.org/licenses/by-sa/2.5"
        assert splash["attribution_required"] is True
        assert splash["credit"] == "Own work"
        assert splash["date"] == "2006-06-11"
        assert splash["url"] == "https://upload.wikimedia.org/wikipedia/commons/d/de/SF_Golden_Gate_Bridge_splash_CA.jpg"
        assert "utm_" not in splash["thumbnail_url"]
        assert result["next_offset"] == 3

    def test_audio_has_duration_and_no_dimensions(self, commons, session):
        session.queue(response(data=load("commons_audio")))
        results = commons.search("birdsong", media_type="audio")["results"]
        mp3 = next(r for r in results if r["title"] == "File:Birdsong Bourne Woods 2020-04-27 0722.mp3")
        assert mp3["mime_type"] == "audio/mpeg"
        assert mp3["duration_seconds"] == pytest.approx(30.65)
        assert mp3["width"] is None and mp3["height"] is None
        assert mp3["artist"] == "Robert EA Harvey"
        assert session.last["params"]["gsrsearch"] == "filetype:audio birdsong"

    @pytest.mark.parametrize("alias,filetype", [("photo", "bitmap"), ("SVG", "drawing"), ("diagram", "drawing"),
                                                ("video", "video"), ("sound", "audio")])
    def test_media_type_aliases(self, commons, session, alias, filetype):
        session.queue(response(data={}))
        commons.search("x", media_type=alias)
        assert session.last["params"]["gsrsearch"] == f"filetype:{filetype} x"

    def test_no_media_type(self, commons, session):
        session.queue(response(data={}))
        result = commons.search("x")
        assert session.last["params"]["gsrsearch"] == "x"
        assert result["results"] == [] and result["media_type"] is None

    def test_unknown_media_type(self, commons):
        with pytest.raises(WikiError, match="Unknown media_type 'pdf'"):
            commons.search("x", media_type="pdf")

    def test_clamps_limit_and_thumb_width(self, commons, session):
        session.queue(response(data={}))
        commons.search("x", limit=0, thumb_width=99999)
        assert session.last["params"]["gsrlimit"] == 1
        assert session.last["params"]["iiurlwidth"] == 3000


class TestFile:
    def test_details_with_categories(self, commons, session):
        session.queue(response(data=load("commons_file")))
        result = commons.file("SF Golden Gate Bridge splash CA.jpg")
        assert session.last["params"]["titles"] == "File:SF Golden Gate Bridge splash CA.jpg"
        assert result["license"] == "CC BY-SA 2.5"
        assert result["categories"] == ["Golden Gate Bridge from Fort Point", "Golden Gate Bridge in fog",
                                        "Splashing water waves"]

    def test_missing(self, commons, session):
        session.queue(response(data={"query": {"pages": [{"title": "File:Nope.jpg", "missing": True}]}}))
        with pytest.raises(WikiError, match="No file named 'File:Nope.jpg'"):
            commons.file("Nope.jpg")


class TestFileTitle:
    @pytest.mark.parametrize("given,expected", [
        ("Example.jpg", "File:Example.jpg"),
        ("File:Example.jpg", "File:Example.jpg"),
        ("file: Example.jpg", "File:Example.jpg"),
        ("Image:Example.jpg", "File:Example.jpg"),
        ("Some_File_Name.png", "File:Some File Name.png"),
        ("https://commons.wikimedia.org/wiki/File:Golden_Gate_bridge_3.jpg", "File:Golden Gate bridge 3.jpg"),
        ("https://en.wikipedia.org/wiki/File:Caf%C3%A9.jpg", "File:Café.jpg"),
        ("Ratio 16:9.png", "File:Ratio 16:9.png"),
    ])
    def test_normalizes(self, given, expected):
        assert _file_title(given) == expected

    def test_url_without_wiki_path(self):
        with pytest.raises(WikiError, match="file page URL"):
            _file_title("https://upload.wikimedia.org/a/b.jpg")

    def test_empty(self):
        with pytest.raises(WikiError, match="required"):
            _file_title(" ")
