# Tool Reference

Complete reference for all tools exposed by the Wikipedia MCP server.

---

## Table of Contents

- [search\_wikipedia](#search_wikipedia)
- [get\_wikipedia\_summary](#get_wikipedia_summary)
- [get\_wikipedia\_page](#get_wikipedia_page)
- [get\_wikipedia\_languages](#get_wikipedia_languages)
- [search\_wikimedia\_commons](#search_wikimedia_commons)
- [get\_commons\_file](#get_commons_file)
- [Commons File Fields](#commons-file-fields)
- [Error Handling](#error-handling)

---

## search\_wikipedia

Search one Wikipedia language edition for articles.

**Parameters**

| Parameter | Type    | Required | Description |
|-----------|---------|----------|-------------|
| query     | string  | yes      | Search terms. CirrusSearch syntax such as `intitle:` and quoted phrases works. |
| language  | string  | no       | Language edition (default `en`). |
| limit     | integer | no       | Results per page, 1–50 (default 10). |
| offset    | integer | no       | Paging offset; pass `next_offset` from the previous call. |

**Returns**

| Field       | Type    | Description |
|-------------|---------|-------------|
| query       | string  | The query |
| language    | string  | Language edition searched |
| total_hits  | integer | Approximate number of matches |
| suggestion  | string  | Spelling suggestion, or null |
| results     | list    | `title`, `page_id`, `snippet` (plain text), `word_count`, `last_edited`, `url` |
| next_offset | integer | Offset of the next page, or null on the last page |

---

## get\_wikipedia\_summary

The article's introduction, short description, and main image. Redirects are followed.

**Parameters**

| Parameter | Type   | Required | Description |
|-----------|--------|----------|-------------|
| title     | string | yes      | Article title. The case of the first letter doesn't matter. |
| language  | string | no       | Language edition (default `en`). |

**Returns**

| Field           | Type    | Description |
|-----------------|---------|-------------|
| title           | string  | Canonical title (after redirects) |
| page_id         | integer | Page ID |
| url             | string  | Article URL |
| description     | string  | Short description, or null |
| language        | string  | Page language |
| disambiguation  | boolean | True when the page lists several meanings |
| redirected_from | string  | Present when the title was a redirect |
| summary         | string  | Plain-text introduction |
| image           | object  | `thumbnail_url` (640 px) and `url` (original); present only if the article has a main image |

---

## get\_wikipedia\_page

The full article as plain text, split into sections.

**Parameters**

| Parameter | Type    | Required | Description |
|-----------|---------|----------|-------------|
| title     | string  | yes      | Article title. |
| language  | string  | no       | Language edition (default `en`). |
| section   | string  | no       | Return only this section and its subsections (heading match is case-insensitive). |
| max_chars | integer | no       | Cap on returned text (default 20000; 0 for no limit). |

**Returns:** everything `get_wikipedia_summary` returns except `summary` and `image`, plus:

| Field     | Type    | Description |
|-----------|---------|-------------|
| outline   | list    | Every heading in the article: `heading`, `level` (2 = `==`, 3 = `===`, ...) |
| sections  | list    | `heading`, `level`, `text`. The lead section has heading null and level 1. |
| truncated | boolean | True if text was cut at `max_chars` (a `note` explains how to get the rest) |

Tables, infoboxes, and math are not included in the plain text.

---

## get\_wikipedia\_languages

Other language editions with an article on the same topic.

**Parameters**

| Parameter       | Type   | Required | Description |
|-----------------|--------|----------|-------------|
| title           | string | yes      | Article title in the source language. |
| language        | string | no       | Source language edition (default `en`). |
| target_language | string | no       | Return only this language's version. |

**Returns:** `title`, `language`, `count`, and `versions`, each with:

| Field    | Type   | Description |
|----------|--------|-------------|
| language | string | Language code, e.g. `gsw` |
| wiki     | string | Wiki subdomain to pass as `language` in follow-up calls, e.g. `als` |
| name     | string | Language name in English |
| autonym  | string | Language name in itself, e.g. `日本語` |
| title    | string | Article title in that language |
| url      | string | Article URL |

---

## search\_wikimedia\_commons

Search Wikimedia Commons for media files.

**Parameters**

| Parameter   | Type    | Required | Description |
|-------------|---------|----------|-------------|
| query       | string  | yes      | Search terms. |
| media_type  | string  | no       | `image` (photos and other bitmaps; alias `photo`), `drawing` (SVG and other vector graphics; aliases `svg`, `vector`, `diagram`), `audio` (alias `sound`), or `video`. |
| limit       | integer | no       | Results per page, 1–50 (default 10). |
| offset      | integer | no       | Paging offset; pass `next_offset` from the previous call. |
| thumb_width | integer | no       | Thumbnail width in pixels (default 640). Commons rounds up to its standard sizes. |

**Returns:** `query`, `media_type`, `results` (a list of [Commons file fields](#commons-file-fields)), and `next_offset`.

---

## get\_commons\_file

Details for one Commons file.

**Parameters**

| Parameter   | Type    | Required | Description |
|-------------|---------|----------|-------------|
| title       | string  | yes      | `File:Example.jpg`, `Example.jpg`, or the file page URL (Commons or Wikipedia). |
| thumb_width | integer | no       | Thumbnail width in pixels (default 1280). |

**Returns:** the [Commons file fields](#commons-file-fields) plus `categories` (list of category names).

---

## Commons File Fields

| Field                | Type    | Description |
|----------------------|---------|-------------|
| title                | string  | `File:...` title |
| file_page            | string  | The file's page on Commons, with full licensing details |
| url                  | string  | Original file |
| thumbnail_url        | string  | Scaled preview, when Commons can render one (not for audio) |
| mime_type            | string  | e.g. `image/jpeg`, `image/svg+xml`, `audio/mpeg`, `video/webm` |
| size                 | integer | Bytes |
| width, height        | integer | Pixels, or null for audio |
| duration_seconds     | number  | Audio and video only |
| description          | string  | Plain-text description |
| artist               | string  | Author |
| credit               | string  | Source, e.g. `Own work` |
| license              | string  | e.g. `CC BY-SA 4.0`, `Public domain` |
| license_url          | string  | License text |
| attribution_required | boolean | Whether reuse must credit the author |
| date                 | string  | Date created, as recorded on Commons |
| restrictions         | string  | Present when there are extra restrictions (trademarks, personality rights) |

---

## Error Handling

Bad input and unavailable pages return:

```json
{"error": "No en.wikipedia.org article titled 'Zzqxj'. Use search_wikipedia to find the exact title."}
```

Other errors include an invalid `language`, an unknown `section` (the error lists the valid headings), an unknown `media_type`, a missing Commons file, a timeout, and rate limiting that lasts longer than `WIKI_MAX_RETRY_WAIT`.
