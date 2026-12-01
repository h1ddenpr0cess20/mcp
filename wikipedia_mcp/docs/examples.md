# Usage Examples

Practical workflows for the Wikipedia MCP server.

---

## Table of Contents

- [Look Something Up](#look-something-up)
- [Read a Long Article Efficiently](#read-a-long-article-efficiently)
- [Work Across Languages](#work-across-languages)
- [Find Freely Licensed Media](#find-freely-licensed-media)
- [Compare with Grokipedia](#compare-with-grokipedia)
- [Sample Questions for an AI Assistant](#sample-questions-for-an-ai-assistant)

---

## Look Something Up

```
search_wikipedia(query="golden gate bridge")
get_wikipedia_summary(title="Golden Gate Bridge")
```

If `disambiguation` is true, the summary lists the possible meanings; pick one and call again with that title.

---

## Read a Long Article Efficiently

Get the start of the article and its outline, then only the parts you need:

```
get_wikipedia_page(title="Python (programming language)", max_chars=3000)
get_wikipedia_page(title="Python (programming language)", section="History")
```

---

## Work Across Languages

Search and read in any edition:

```
search_wikipedia(query="Kuckucksuhr", language="de")
get_wikipedia_summary(title="富士山", language="ja")
```

Find the same article in another language and read it there:

```
get_wikipedia_languages(title="Mount Fuji", target_language="ja")
→ versions: [{"wiki": "ja", "title": "富士山", "autonym": "日本語", ...}]
get_wikipedia_page(title="富士山", language="ja")
```

Always pass the returned `wiki` value as `language`. It is usually the same as the language code, but not always (Alemannic is `gsw`, but its wiki is `als`).

---

## Find Freely Licensed Media

```
search_wikimedia_commons(query="golden gate bridge fog", media_type="image", limit=5)
search_wikimedia_commons(query="map of europe", media_type="drawing")
search_wikimedia_commons(query="humpback whale song", media_type="audio")
get_commons_file(title="File:SF Golden Gate Bridge splash CA.jpg")
```

When reusing a file, credit it with its `artist`, `license`, and `file_page`, e.g. *"Daniel Schwen, CC BY-SA 2.5, via Wikimedia Commons"*.

The main image from `get_wikipedia_summary` is usually a Commons file too: pass its file name to `get_commons_file` for the license.

---

## Compare with Grokipedia

With `grokipedia_mcp` also connected:

```
get_wikipedia_summary(title="Large language model")
scrape_grokipedia(page_title="Large language model")
```

---

## Sample Questions for an AI Assistant

- "What does the German Wikipedia say about the Black Forest?"
- "Summarize the History section of the Python article."
- "Which languages have an article on Mount Fuji, and what's it called in Korean?"
- "Find a public-domain photo of the Moon landing and tell me how to credit it."
- "Find an SVG map of Japan's prefectures."
