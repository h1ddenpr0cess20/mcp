"""Markdown rendering and plain-text helpers for blog posts."""

import html
import re

from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from pygments import highlight as _pygmentize
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

_FORMATTER = HtmlFormatter(nowrap=True)  # bare <span class="k">…</span>; the colors live in blog.css
_LANGUAGE = re.compile(r"[A-Za-z0-9_+#.-]{1,40}")


def highlight_code(code: str, lang: str, attrs) -> str:
    """Color a fenced code block whose language Pygments knows. Anything else falls back to plain escaped text.

    Pygments escapes every character of the code, and the language name is checked and escaped, so a
    code block can never carry markup into the page."""
    lang = (lang or "").strip().split()[0] if (lang or "").strip() else ""
    label = lang if _LANGUAGE.fullmatch(lang) else ""
    try:
        lexer = get_lexer_by_name(label, stripnl=False, ensurenl=False) if label else None
    except ClassNotFound:
        lexer = None
    body = _pygmentize(code, lexer, _FORMATTER) if lexer else html.escape(code)
    language = f' data-lang="{html.escape(label)}"' if label else ""
    css = f' class="language-{html.escape(label)}"' if label else ""
    return f'<pre class="highlight"{language}><code{css}>{body}</code></pre>\n'


def _heading_id(title: str) -> str:
    """Heading anchors get a prefix so a heading can never reuse an id the page itself relies on."""
    slug = re.sub(r"[^\w\s-]", "", title.lower()).strip()
    return "section-" + (re.sub(r"[\s_]+", "-", slug).strip("-") or "untitled")


# Raw HTML in a post is escaped rather than passed through, and markdown-it
# refuses javascript:/vbscript:/file: links, so a post can never inject script
# into the blog even when its text came from an untrusted source.
_md = (
    MarkdownIt("commonmark", {"html": False, "linkify": True, "typographer": True, "highlight": highlight_code})
    .enable(["table", "strikethrough", "linkify", "replacements", "smartquotes"])
    .use(footnote_plugin)
    .use(tasklists_plugin)
    .use(anchors_plugin, min_level=2, max_level=4, slug_func=_heading_id, permalink=True, permalinkSymbol="#",
         permalinkBefore=False)
)


def _link_open(self, tokens, idx, options, env):
    tokens[idx].attrSet("rel", "noopener noreferrer")
    return self.renderToken(tokens, idx, options, env)


_md.add_render_rule("link_open", _link_open)


def render_markdown(text: str) -> str:
    """Render Markdown to an HTML fragment. Raw HTML in the source is escaped."""
    return _md.render(text or "")


def _inline_text(token) -> str:
    parts = []
    for child in token.children or []:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif child.type == "image":
            parts.append(child.content)
    return "".join(parts)


def plain_text(text: str) -> str:
    """Return the readable text of a Markdown document with the syntax removed."""
    parts = []
    for token in _md.parse(text or ""):
        if token.type == "inline":
            parts.append(_inline_text(token))
        elif token.type in ("fence", "code_block"):
            parts.append(token.content)
    return "\n".join(part.strip() for part in parts if part.strip())


def word_count(text: str) -> int:
    """Count the words in a Markdown document, ignoring the syntax."""
    return len(plain_text(text).split())


def make_excerpt(text: str, limit: int = 200) -> str:
    """Build a short plain-text excerpt from the opening paragraphs of a post."""
    tokens = _md.parse(text or "")
    paragraphs = []
    length = 0
    for index, token in enumerate(tokens):
        # Top-level paragraphs only: list items and quotes also contain paragraphs, but they are not an introduction.
        if token.type == "inline" and index > 0 and tokens[index - 1].type == "paragraph_open" and tokens[index - 1].level == 0:
            paragraph = _inline_text(token).strip()
            if paragraph:
                paragraphs.append(paragraph)
                length += len(paragraph) + 1
                if length >= limit:
                    break
    flat = re.sub(r"\s+", " ", " ".join(paragraphs) or plain_text(text)).strip()
    if len(flat) <= limit:
        return flat
    head = flat[:limit]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:.-") + "…"
