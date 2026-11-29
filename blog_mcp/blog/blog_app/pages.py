"""HTML for every page of the blog.

Every value interpolated into markup goes through ``_e`` (HTML escaping) or
``_q`` (URL path escaping). Post bodies arrive already rendered, with raw HTML
escaped, by ``render.render_markdown``. Pages never contain inline scripts or
styles: the stylesheet and the editor script are served from /static.

``ctx`` is a dict: ``site`` (title, description), ``user`` (the logged-in
username or None), ``csrf`` (the session's CSRF token or None).
"""

import html
from datetime import datetime
from math import ceil
from urllib.parse import quote, urlencode

from .discovery import agent_discovery_links


def _e(value) -> str:
    return html.escape(str(value), quote=True)


def _q(value) -> str:
    return quote(str(value), safe="")


def format_date(iso: str | None) -> str:
    """Format a stored UTC timestamp as 'November 27, 2026'."""
    if not iso:
        return ""
    try:
        parsed = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return str(iso)
    return f"{parsed:%B} {parsed.day}, {parsed.year}"


def format_short_date(iso: str | None) -> str:
    """Format a stored UTC timestamp as 'Nov 27, 2026'."""
    if not iso:
        return ""
    try:
        parsed = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return str(iso)
    return f"{parsed:%b} {parsed.day}, {parsed.year}"


def format_size(size: int) -> str:
    """A file size for people: 512 B, 1.5 KB, 3.0 MB."""
    value = float(size or 0)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def reading_minutes(word_count: int) -> int:
    return max(1, ceil((word_count or 0) / 200))


def _csrf_field(ctx: dict) -> str:
    return f'<input type="hidden" name="csrf" value="{_e(ctx.get("csrf") or "")}">'


def _current(ctx: dict, href: str, prefix: bool = False) -> str:
    """aria-current for the navigation link of the page being shown."""
    path = ctx.get("path") or ""
    hit = path == href or (prefix and path.startswith(href))
    return ' aria-current="page"' if hit else ""


def layout(ctx: dict, title: str, content: str, query: str = "", editor: bool = False, nav: bool = True, head: str = "") -> str:
    """Wrap page content in the shared shell: admin bar, header, navigation, search box, footer."""
    site = ctx["site"]
    page_title = f"{title} · {site['title']}" if title else site["title"]
    description = f'<p class="tagline">{_e(site["description"])}</p>' if site.get("description") else ""
    script = '<script src="/static/admin.js" defer></script>' if editor else ""
    adminbar = ""
    if ctx.get("user"):
        adminbar = (
            '<div class="adminbar"><div class="wrap">'
            f'<a href="/admin"{_current(ctx, "/admin")}>Dashboard</a>'
            f'<a href="/admin/new"{_current(ctx, "/admin/new")}>New post</a>'
            f'<div class="who"><span>Signed in as {_e(ctx["user"])}</span>'
            f'<form method="post" action="/logout" class="inline">{_csrf_field(ctx)}'
            '<button type="submit" class="link">Log out</button></form></div>'
            '</div></div>'
        )
    if not nav:
        navigation = ""
    else:
        login = "" if ctx.get("user") else f'<a href="/login"{_current(ctx, "/login")}>Log in</a>'
        navigation = (
            f'<nav class="main" aria-label="Site"><a href="/"{_current(ctx, "/")}>Posts</a>'
            f'<a href="/tags"{_current(ctx, "/tag", prefix=True)}>Tags</a>{login}'
            '<form action="/search" method="get" role="search" class="search">'
            f'<input type="search" name="q" value="{_e(query)}" placeholder="Search" aria-label="Search posts"></form></nav>'
        )
    feed = '<a href="/feed.xml">Feed</a>' if ctx.get("public") else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
{'' if ctx.get('indexable') else '<meta name="robots" content="noindex, nofollow">'}
<title>{_e(page_title)}</title>
{agent_discovery_links() if ctx.get('public') else ''}{head}
<link rel="stylesheet" href="/static/blog.css">
{script}
</head>
<body class="{'wide' if editor else ''}">
{adminbar}
<header class="site"><div class="wrap">
<div class="masthead"><div class="brand-block"><a class="brand" href="/">{_e(site['title'])}</a>{description}</div>{navigation}</div>
</div></header>
<main class="wrap">
{content}
</main>
<footer class="site"><div class="wrap"><span>{_e(site['title'])}</span><span class="spacer"></span>{feed}</div></footer>
</body>
</html>
"""


# --- reading pages -----------------------------------------------------------

def _tag_links(tags: list[str]) -> str:
    if not tags:
        return ""
    links = "".join(f'<a class="tag" href="/tag/{_q(tag)}">#{_e(tag)}</a>' for tag in tags)
    return f'<div class="tags">{links}</div>'


def _meta(post: dict) -> str:
    date = post.get("published_at") if post["status"] == "published" else post.get("updated_at")
    when = f'<time datetime="{_e(date or "")}">{_e(format_date(date))}</time>'
    return f'{when}<span class="sep" aria-hidden="true">·</span>{reading_minutes(post["word_count"])} min read'


def _entry(post: dict, show_draft_badge: bool = True) -> str:
    badge = ' <span class="badge">Draft</span>' if show_draft_badge and post["status"] == "draft" else ""
    snippet = post.get("snippet") or post["summary"]
    summary = f"<p>{_e(snippet)}</p>" if snippet else ""
    return (
        f'<article class="entry"><p class="meta">{_meta(post)}</p>'
        f'<h2><a href="/post/{_q(post["slug"])}">{_e(post["title"])}</a>{badge}</h2>'
        f'{summary}{_tag_links(post["tags"])}</article>'
    )


def _pager(base: str, page: int, total: int, page_size: int, extra: dict | None = None) -> str:
    def link(target: int, label: str) -> str:
        params = dict(extra or {})
        if target > 1:
            params["page"] = target
        href = base + (f"?{urlencode(params)}" if params else "")
        return f'<a href="{_e(href)}">{label}</a>'

    if page == 1 and page * page_size >= total:
        return ""
    newer = link(page - 1, "← Newer") if page > 1 else "<span></span>"
    older = link(page + 1, "Older →") if page * page_size < total else "<span></span>"
    return f'<nav class="pager">{newer}{older}</nav>'


def post_list(ctx: dict, heading: str, listing: dict, base: str, page: int, page_size: int, empty: str, head: str = "") -> str:
    """A paginated list of published posts (home and tag pages)."""
    entries = "".join(_entry(post) for post in listing["posts"])
    entries = f'<div class="entries">{entries}</div>' if entries else f'<div class="empty-state"><p class="empty">{_e(empty)}</p></div>'
    # The home page needs no visible "Posts" heading under the blog's name; screen readers still get one.
    head_html = f'<h2 class="sr-only">{_e(heading)}</h2>' if base == "/" else f'<div class="page-head"><h2>{_e(heading)}</h2></div>'
    content = f"{head_html}{entries}{_pager(base, page, listing['total'], page_size)}"
    return layout(ctx, heading if base != "/" else "", content, head=head)


def post_page(ctx: dict, post: dict, body_html: str, head: str = "") -> str:
    banner = ""
    if post["status"] == "draft":
        banner = '<p class="banner">This post is a draft. Only you can see it.</p>'
    edit = ""
    if ctx.get("user"):
        edit = f'<a class="button small edit" href="/admin/edit/{_q(post["slug"])}">Edit this post</a>'
    content = (
        '<a class="back" href="/">← All posts</a>'
        f'<article><header class="post-header"><h1>{_e(post["title"])}</h1>'
        f'<div class="meta">{_meta(post)}{edit}</div>{_tag_links(post["tags"])}</header>{banner}'
        f'<div class="post-body">{body_html}</div></article>{attachments_section(post.get("attachments", []))}'
    )
    return layout(ctx, post["title"], content, head=head)


def tags_page(ctx: dict, tags: list[dict]) -> str:
    items = "".join(
        f'<li><a class="tag" href="/tag/{_q(t["tag"])}">#{_e(t["tag"])}<span class="count">{t["count"]}</span></a></li>' for t in tags
    )
    body = f'<ul class="tag-cloud">{items}</ul>' if items else '<div class="empty-state"><p class="empty">No tags yet.</p></div>'
    return layout(ctx, "Tags", f'<div class="page-head"><h2>Tags</h2></div>{body}')


def search_page(ctx: dict, query: str, posts: list[dict] | None) -> str:
    form = (
        '<form action="/search" method="get" role="search" class="search-page">'
        f'<input type="search" name="q" value="{_e(query)}" placeholder="Search posts" aria-label="Search posts"'
        f'{"" if query else " autofocus"}></form>'
    )
    if posts is None:
        body = '<p class="empty">Type a word or phrase to search.</p>'
        count = ""
    elif not posts:
        body = f'<div class="empty-state"><p class="empty">No posts match “{_e(query)}”.</p></div>'
        count = ""
    else:
        body = '<div class="entries">' + "".join(_entry(post) for post in posts) + "</div>"
        count = f'<p class="meta">{len(posts)} result{"" if len(posts) == 1 else "s"} for “{_e(query)}”</p>'
    return layout(ctx, "Search", f'<div class="page-head"><h2>Search</h2>{count}</div>{form}{body}', query=query)


def message_page(ctx: dict, title: str, message: str) -> str:
    return layout(ctx, title, f'<div class="page-head"><h2>{_e(title)}</h2></div><p class="empty">{_e(message)}</p>'
                              '<p><a class="button" href="/">← Back to the blog</a></p>')


def not_found_page(ctx: dict, message: str = "That page does not exist.") -> str:
    return message_page(ctx, "Not found", message)


# --- login -------------------------------------------------------------------

def login_page(ctx: dict, error: str = "", next_url: str = "/admin", username: str = "") -> str:
    banner = f'<p class="banner error" role="alert">{_e(error)}</p>' if error else ""
    content = f"""<div class="login-wrap"><form method="post" action="/login" class="card login">
<h2>Log in</h2><p class="meta">to write and manage posts</p>{banner}
<input type="hidden" name="next" value="{_e(next_url)}">
<label>Username <input name="username" value="{_e(username)}" autocomplete="username" required{'' if username else ' autofocus'}></label>
<label>Password <input type="password" name="password" autocomplete="current-password" required{' autofocus' if username else ''}></label>
<button type="submit" class="primary">Log in</button>
</form></div>"""
    return layout(ctx, "Log in", content, nav=False)


# --- admin -------------------------------------------------------------------

def _action_form(ctx: dict, action: str, slug: str, label: str, confirm: str = "", css: str = "link") -> str:
    confirm_attr = f' data-confirm="{_e(confirm)}"' if confirm else ""
    return (
        f'<form method="post" action="/admin/{action}/{_q(slug)}" class="inline"{confirm_attr}>{_csrf_field(ctx)}'
        f'<button type="submit" class="{css}">{label}</button></form>'
    )


def dashboard_page(ctx: dict, listing: dict, stats: dict, status: str, page: int, page_size: int, notice: str = "") -> str:
    def tab(value: str, label: str, count: int) -> str:
        href = "/admin" if value == "all" else f"/admin?status={value}"
        current = ' aria-current="page" class="current"' if value == status else ""
        return f'<a href="{href}"{current}>{label} <span class="count">{count}</span></a>'

    tabs = (
        '<nav class="tabs">' + tab("all", "All", stats["total"]) + tab("draft", "Drafts", stats["drafts"])
        + tab("published", "Published", stats["published"]) + "</nav>"
    )
    rows = []
    for post in listing["posts"]:
        slug = post["slug"]
        toggle = (_action_form(ctx, "unpublish", slug, "Unpublish", css="small") if post["status"] == "published"
                  else _action_form(ctx, "publish", slug, "Publish", css="small"))
        published = post["status"] == "published"
        date = post["published_at"] if published else post["updated_at"]
        when = format_short_date(date)
        when_title = ("Published " if published else "Last edited ") + format_date(date)
        tags = f' · {_e(", ".join(post["tags"]))}' if post.get("tags") else ""
        rows.append(
            f'<tr><td class="title"><a href="/admin/edit/{_q(slug)}">{_e(post["title"])}</a>'
            f'<div class="meta">/{_e(slug)}{tags}</div></td>'
            f'<td class="status"><span class="badge {_e(post["status"])}">{_e(post["status"])}</span></td>'
            f'<td class="date meta"><time datetime="{_e(date or "")}" title="{_e(when_title)}">{_e(when)}</time></td>'
            f'<td class="actions"><div class="row-actions"><a class="button ghost small" href="/post/{_q(slug)}">View</a>'
            f'<a class="button small" href="/admin/edit/{_q(slug)}">Edit</a>{toggle}'
            f'{_action_form(ctx, "delete", slug, "Delete", confirm="Delete this post permanently?", css="small danger")}</div></td></tr>'
        )
    if rows:
        table = ('<table class="posts"><thead><tr><th>Post</th><th>Status</th><th>Date</th>'
                 '<th><span class="sr-only">Actions</span></th></tr></thead><tbody>' + "".join(rows) + "</tbody></table>")
    else:
        table = ('<div class="empty-state"><p class="empty">Nothing here yet.</p>'
                 '<a class="button primary" href="/admin/new">Write your first post</a></div>')
    flash = f'<p class="banner ok" role="status">{_e(notice)}</p>' if notice else ""
    extra = {"status": status} if status != "all" else None
    head = ('<div class="head"><h2>Dashboard</h2><div class="actions"><a class="button" href="/">View blog</a>'
            '<a class="button primary" href="/admin/new">New post</a></div></div>')
    stats_row = (
        '<div class="stats">'
        f'<div class="stat"><b>{stats["published"]}</b><span>Published</span></div>'
        f'<div class="stat"><b>{stats["drafts"]}</b><span>Drafts</span></div>'
        f'<div class="stat"><b>{stats.get("tags", 0)}</b><span>Tags</span></div></div>'
    )
    return layout(ctx, "Dashboard", head + flash + stats_row + tabs + table + _pager("/admin", page, listing["total"], page_size, extra))


def editor_page(ctx: dict, post: dict | None, form: dict, error: str = "", notice: str = "") -> str:
    """The post editor. `form` holds the field values to show; `post` is the saved post when editing."""
    editing = post is not None
    action = f"/admin/edit/{_q(post['slug'])}" if editing else "/admin/new"
    banner = f'<p class="banner error" role="alert">{_e(error)}</p>' if error else ""
    flash = f'<p class="banner ok" role="status">{_e(notice)}</p>' if notice else ""
    version = f'<input type="hidden" name="version" value="{_e(post["version"])}">' if editing else ""
    status = post["status"] if editing else "new"
    buttons = ['<button type="submit" name="action" value="save" class="primary">Save draft</button>' if status in ("new", "draft")
               else '<button type="submit" name="action" value="save" class="primary">Save changes</button>']
    if status in ("new", "draft"):
        buttons.append('<button type="submit" name="action" value="publish">Publish</button>')
    else:
        buttons.append('<button type="submit" name="action" value="unpublish">Unpublish</button>')
    view = f'<a class="button ghost" href="/post/{_q(post["slug"])}">View post</a>' if editing else ""
    heading = "Edit post" if editing else "New post"
    state = f'<span class="badge {_e(status)}">{_e(status)}</span>' if editing else ""
    delete = ""
    if editing:
        button = _action_form(ctx, "delete", post["slug"], "Delete this post", confirm="Delete this post permanently?", css="small danger")
        delete = f'<div class="danger-zone"><p>Deleting a post removes it and its attachments for good.</p>{button}</div>'
    content = f"""<div class="head"><h2>{heading} {state}</h2></div>{banner}{flash}
<form method="post" action="{action}" id="editor" class="editor" data-csrf="{_e(ctx.get('csrf') or '')}">
{_csrf_field(ctx)}{version}
<label>Title <input name="title" value="{_e(form.get('title', ''))}" maxlength="200"
placeholder="A title for your post" required autofocus></label>
<div class="row">
<label>Address <span class="field-hint">/post/…</span> <input name="slug" value="{_e(form.get('slug', ''))}" maxlength="100"
placeholder="Made from the title if empty"></label>
<label>Tags <span class="field-hint">comma separated</span> <input name="tags" value="{_e(form.get('tags', ''))}"
placeholder="python, notes"></label>
</div>
<label>Summary <textarea name="summary" rows="2" maxlength="500"
placeholder="Optional. Shown in lists; defaults to the start of the post.">{_e(form.get('summary', ''))}</textarea></label>
<div class="panes">
<div class="pane">
<div class="pane-head"><span>Markdown</span>
<span class="tools"><span id="upload-status" class="meta" role="status"></span>
<label class="button small" for="image-file">Add image</label>
<input id="image-file" type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden></span></div>
<div class="toolbar" role="toolbar" aria-label="Formatting" hidden>
<button type="button" data-md="heading" title="Heading">H</button><button type="button" data-md="bold" title="Bold (Ctrl/⌘+B)">B</button>
<button type="button" data-md="italic" title="Italic (Ctrl/⌘+I)"><i>I</i></button>
<button type="button" data-md="code" title="Inline code">&lt;/&gt;</button>
<span class="divider"></span>
<button type="button" data-md="link" title="Link (Ctrl/⌘+K)">Link</button><button type="button" data-md="quote" title="Quote">“ ”</button>
<button type="button" data-md="list" title="Bulleted list">• List</button>
<button type="button" data-md="ordered" title="Numbered list">1. List</button>
<button type="button" data-md="codeblock" title="Code block">Code block</button>
</div>
<textarea id="body" name="body" rows="26" spellcheck="true" placeholder="Write in Markdown…">{_e(form.get('body', ''))}</textarea>
</div>
<div class="pane">
<div class="pane-head"><span>Preview</span></div>
<div id="preview" class="post-body preview" aria-live="polite"></div>
</div>
</div>
<div class="bar">{''.join(buttons)}{view}<span class="meta hint"><span id="word-count"></span>
<span id="dirty" class="unsaved" hidden>Unsaved changes</span>
<span><kbd>Ctrl/⌘</kbd> <kbd>S</kbd> saves</span></span></div>
</form>{attachments_editor(ctx, post)}{delete}"""
    return layout(ctx, heading, content, editor=True)


# --- attachments -------------------------------------------------------------

def _file_links(attachment: dict, extra: str = "") -> str:
    view = f'<a href="/files/{_q(attachment["id"])}/view">View</a> ' if attachment["is_text"] else ""
    return f'<span class="file-links">{view}<a href="/files/{_q(attachment["id"])}">Download</a>{extra}</span>'


def _file_label(attachment: dict) -> str:
    return f'<span class="file-name">{_e(attachment["filename"])}</span> <span class="meta">{_e(format_size(attachment["size"]))}</span>'


def attachments_section(attachments: list[dict]) -> str:
    """The files attached to a post, as shown to readers."""
    if not attachments:
        return ""
    items = "".join(f"<li>{_file_label(a)} {_file_links(a)}</li>" for a in attachments)
    return f'<section class="attachments"><h2>Attachments</h2><ul class="files">{items}</ul></section>'


def attachment_editor_items(ctx: dict, slug: str, attachments: list[dict]) -> str:
    """The attachment list inside the editor: each file can be linked from the text or removed."""
    if not attachments:
        return '<p class="empty">No files attached yet.</p>'
    rows = []
    for a in attachments:
        label = a["filename"].replace("[", "").replace("]", "")
        controls = (
            f' <button type="button" class="link" data-insert="[{_e(label)}](/files/{_q(a["id"])})">Insert link</button> '
            f'<form method="post" action="/admin/detach/{_q(slug)}/{_q(a["id"])}" class="inline" '
            f'data-confirm="Remove this file from the post?">{_csrf_field(ctx)}'
            f'<button type="submit" class="link danger">Remove</button></form>'
        )
        rows.append(f'<li>{_file_label(a)} {_file_links(a, controls)}</li>')
    return f'<ul class="files">{"".join(rows)}</ul>'


def attachments_editor(ctx: dict, post: dict | None) -> str:
    """The attachments area under the editor. Files attach to a saved post, so a new post has to be saved first."""
    if post is None:
        return ('<section class="attachments"><h2>Attachments</h2>'
                '<p class="empty">Save the post first, then you can attach files to it.</p></section>')
    upload = (
        f'<form method="post" action="/admin/attach/{_q(post["slug"])}" enctype="multipart/form-data" id="attach-form" class="attach">'
        f'{_csrf_field(ctx)}<input type="file" name="file" id="attach-input" multiple required>'
        '<button type="submit">Attach</button><span id="attach-status" class="meta" role="status"></span></form>'
    )
    return (
        '<section class="attachments"><h2>Attachments</h2>'
        '<p class="meta">Code, documents, data, anything. Readers can download them; the blog never opens or runs them.</p>'
        f'<div id="attachment-list">{attachment_editor_items(ctx, post["slug"], post.get("attachments", []))}</div>{upload}</section>'
    )


def attachment_page(ctx: dict, record: dict, text: str | None, truncated: bool) -> str:
    """A text attachment shown in the browser as escaped text. It is never interpreted as HTML or script."""
    back = f'<a href="/post/{_q(record["post_slug"])}">Back to the post</a>'
    head = (
        f'<h1>{_e(record["filename"])}</h1><p class="meta">{_e(format_size(record["size"]))} · '
        f'<a href="/files/{_q(record["id"])}">Download</a> · {back}</p>'
    )
    if text is None:
        body = '<p class="empty">This file is not text, so it cannot be shown here. Download it to open it.</p>'
    else:
        note = '<p class="banner">Only the start of this file is shown. Download it to see all of it.</p>' if truncated else ""
        body = f'{note}<pre class="code"><code>{_e(text)}</code></pre>'
    return layout(ctx, record["filename"], head + body)
