# Configuration

How to install, run, host, and back up the blog.

---

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Running the Blog](#running-the-blog)
- [Where Your Data Lives](#where-your-data-lives)
- [Logging In and Changing the Password](#logging-in-and-changing-the-password)
- [Private or Public](#private-or-public)
- [Reaching the Blog from Other Devices](#reaching-the-blog-from-other-devices)
- [Behind a Reverse Proxy](#behind-a-reverse-proxy)
- [Keeping It Running](#keeping-it-running)
- [Running in Docker](#running-in-docker)
- [Deployment Checklist](#deployment-checklist)
- [Backups](#backups)
- [Connecting the MCP Server](#connecting-the-mcp-server)

---

## Requirements

- Python 3.11 or later
- No accounts, API keys, or external services

---

## Installation

### Step 1 — Clone the monorepo

```bash
git clone https://github.com/h1ddenpr0cess20/mcp.git
cd mcp
```

### Step 2 — Create and activate the virtual environment

**macOS and Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (Command Prompt):**

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

### Step 3 — Install dependencies

```bash
pip install -r blog_mcp/blog/requirements.txt
```

### Step 4 — Configure (optional)

```bash
cp blog_mcp/blog/.env.example blog_mcp/blog/.env
# Edit .env to set the title, port, or password
```

---

## Running the Blog

```bash
python blog_mcp/blog/blog.py
```

The first time it starts from a terminal, it asks you to choose a password and stores only a hash of it:

```
[blog] 'Private Blog' is running at http://127.0.0.1:9901  (private: everything needs a login)
[blog] Log in as 'owner' with the password you just chose (only a hash of it is stored).
[blog] To choose a different password later, run: python blog_mcp/blog/blog.py set-password
[blog] The MCP server uses the configured API token.
```

On later starts it does not show the password; it tells you how to set a new one. The password is never printed or written into a log. If there is no password yet and the blog is not started from a terminal (for example as a service), it refuses to start and tells you to run `python blog_mcp/blog/blog.py set-password` first.

Stop it with `Ctrl+C`. If the port is already in use it stops with an error instead of starting twice; change `BLOG_PORT`.

A health check for monitors is available at `/healthz` (answers `ok`, no login needed).

---

## Where Your Data Lives

| Variable   | Default      | Description |
|------------|--------------|-------------|
| `BLOG_DIR` | `~/mcp-blog` | Directory holding everything |

| File or folder  | Description |
|-----------------|-------------|
| `blog.db`       | SQLite database: every post, tag, and timestamp |
| `media/`        | Uploaded images, under random names |
| `password_hash` | Salted hash of the login password (the password itself is never stored) |
| `api_token`     | Generated API token (only when `BLOG_API_TOKEN` is unset) |
| `secret_key`    | Key that signs login sessions |
| `attachments/`  | Files attached to posts |

A new `BLOG_DIR` is created with mode `0700` and the files in it are `0600`. A directory that already exists is left as it is, so pointing `BLOG_DIR` at a shared folder does not change its permissions.

Limits: titles up to 200 characters, summaries up to 500, bodies up to 1,000,000, up to 20 tags per post (50 characters each), images up to 8 MB, and attached files up to `BLOG_MAX_ATTACHMENT_MB` (default 25).

---

## Logging In and Changing the Password

| Variable              | Default | Description |
|-----------------------|---------|-------------|
| `BLOG_USERNAME`       | `owner` | Login name (must not contain `:`) |
| `BLOG_PASSWORD`       | *(none)* | A password to hash at startup (see below) |
| `BLOG_PASSWORD_HASH`  | *(none)* | A ready-made password hash; takes priority over `BLOG_PASSWORD` |

**The blog never stores your password.** It keeps a salted hash (PBKDF2-SHA256, 600,000 iterations) in `$BLOG_DIR/password_hash`, readable only by you. Anyone who gets a copy of the data folder or a backup cannot read your password from it, and cannot try guesses against it faster than the hash allows.

To set or change the password:

```bash
python blog_mcp/blog/blog.py set-password   # prompts twice (at least 8 characters)
```

Restart the blog afterwards. Everyone who was logged in is signed out, because sessions are tied to the password.

**Keeping the password out of config files.** `BLOG_PASSWORD` works, but it leaves the plain text in your `.env` and in the process's environment. If you set the password in the environment, prefer a hash:

```bash
python blog_mcp/blog/blog.py hash-password
```

It asks for a password and prints a line to put in your `.env` as `BLOG_PASSWORD_HASH=...`. If either variable is set it takes priority over the stored hash.

**Upgrading from an earlier version.** Earlier versions kept the password in plain text in a file named `blog_password`. When the blog starts it converts that file to a hash, deletes the plain-text file, and tells you so. Your password stays the same. A copy of the old file in a backup is still plain text; delete or replace any such backup.

**The API token is different.** It must stay readable, because the MCP server presents it on every request and finds it in `$BLOG_DIR/api_token`. That file is owner-only, and the token only works for the API (it cannot log in to the website or the editor). If you want it out of a file, set `BLOG_API_TOKEN` yourself and give the same value to the MCP server.

Sessions last 14 days. After 5 wrong passwords from one address within 15 minutes, that address is locked out until the window passes, even if the right password is then entered.

---

## Private or Public

| Variable      | Default | Description |
|---------------|---------|-------------|
| `BLOG_PUBLIC` | `false` | Who can read published posts |

- **`false` (private):** every page needs a login, except the login page, the health check, `robots.txt`, and the static files (stylesheet and editor script). Search engines are told to stay away.
- **`true` (public):** anyone can read published posts, tag pages, search results (published only), and images. Drafts, the dashboard, the editor, and the API still need credentials. Search engines may index the pages.

Image addresses are long random names, so in public mode an image is readable by anyone who has its link, even if only a draft uses it.

---

## Reaching the Blog from Other Devices

| Variable                        | Default     | Description |
|---------------------------------|-------------|-------------|
| `BLOG_HOST`                     | `127.0.0.1` | Address to listen on |
| `BLOG_PORT`                     | `9901`      | Port |
| `BLOG_ALLOWED_HOSTS`            | `127.0.0.1,localhost` | Comma-separated HTTP Host allowlist |
| `BLOG_TLS_CERT`, `BLOG_TLS_KEY` | *(none)*    | PEM files; set both to serve HTTPS |

Set `BLOG_HOST=0.0.0.0` to listen on every network interface. A login sends the password, so on any network other than your own computer it must travel over HTTPS. Either use the options below, or reach the blog through an SSH tunnel or a VPN you trust.

For a quick private setup on your home network, make a self-signed certificate (your browser will ask you to trust it once):

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout ~/mcp-blog/blog.key -out ~/mcp-blog/blog.pem -subj "/CN=blog"
```

```
BLOG_HOST=0.0.0.0
BLOG_TLS_CERT=~/mcp-blog/blog.pem
BLOG_TLS_KEY=~/mcp-blog/blog.key
```

If you listen on a non-loopback address without a certificate the blog still starts, but prints a warning.

---

## Behind a Reverse Proxy

To give the blog a real domain with a trusted certificate, keep it on `127.0.0.1` and put an HTTPS proxy in front. For example, with [Caddy](https://caddyserver.com/), which obtains certificates automatically:

```
blog.example.com {
    reverse_proxy 127.0.0.1:9901
}
```

Set the address the API should use in links:

```
BLOG_PUBLIC_URL=https://blog.example.com
BLOG_ALLOWED_HOSTS=blog.example.com,127.0.0.1,localhost
```

The app rejects requests whose `Host` header is not in `BLOG_ALLOWED_HOSTS` (with a plain `400 Invalid host header`; the MCP server reports this as "The blog refused the host name ..."). Keep `127.0.0.1` in the list if anything on the same machine, such as a health check or an MCP server, talks to the blog directly; list each public hostname and any hostname or LAN IP your proxy/client actually sends. Do not use `*` on an internet-facing deployment. `BLOG_PUBLIC_URL` fixes canonical links to the intended origin instead of reflecting request headers.

The blog trusts `X-Forwarded-Proto` and `X-Forwarded-For` only from `127.0.0.1` (uvicorn's default; change it with the `FORWARDED_ALLOW_IPS` environment variable). That is what makes the session cookie `Secure` over HTTPS and makes login lockouts apply to each visitor rather than to the proxy. When the proxy is on another host or in another container, set `FORWARDED_ALLOW_IPS` to the proxy's address (for example `FORWARDED_ALLOW_IPS=172.18.0.2`); otherwise every visitor shares the proxy's lockout. Do not use `*`: uvicorn then believes the first `X-Forwarded-For` entry, which a visitor can set, so anyone can dodge the login lockout by sending a different fake address with each attempt. Always list the proxy's address, and give a proxy container a fixed address so the setting stays correct (see `deploy/docker-compose.yml`).

With nginx instead of Caddy, raise its upload limit (1 MB by default) to at least `BLOG_MAX_ATTACHMENT_MB`, or larger attachments and images are refused:

```nginx
server {
    listen 443 ssl;
    server_name blog.example.com;
    # ssl_certificate ...; ssl_certificate_key ...;
    client_max_body_size 30m;

    location / {
        proxy_pass http://127.0.0.1:9901;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

The blog must be served from the root of its domain (`https://blog.example.com/`), not a sub-path such as `https://example.com/blog/`: its pages link to `/static/`, `/media/`, and `/files/` at the root.

If the blog is exposed to the internet, use a long password and keep `BLOG_PUBLIC=false` unless you want strangers reading it. It is built for one person's blog, not for heavy traffic.

---

## Keeping It Running

The blog is an ordinary foreground program, so use whatever you normally use to keep one running. On Linux with systemd, a unit such as this keeps it up and starts it at boot (a standard unit; adjust the paths and user, and note it has not been run under systemd as part of this repo's tests):

```ini
[Unit]
Description=Private blog
After=network.target

[Service]
User=you
WorkingDirectory=/home/you/mcp/blog_mcp/blog
ExecStart=/home/you/mcp/.venv/bin/python blog.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now blog
```

Settings come from `blog_mcp/blog/.env` (read from the folder the blog starts in) or the unit's `Environment=` lines.

A service has no terminal, so it cannot ask for a first password. Run `python blog_mcp/blog/blog.py set-password` once as the service's user (with the same `BLOG_DIR`) before enabling the unit, or set `BLOG_PASSWORD_HASH`. Without either, the blog exits with a message saying so.

---

## Running in Docker

`blog_mcp/blog/Dockerfile` builds an image that runs the blog as an unprivileged user, keeps all data in `/data`, listens on port 9901, and reports health from `/healthz`.

```bash
cd blog_mcp/blog
docker build -t blog .
docker volume create blog-data

# once: choose the login password (stored as a hash on the volume)
docker run -it --rm -v blog-data:/data blog set-password

# start it, reachable only from this machine; put an HTTPS proxy in front for anything else
docker run -d --name blog --restart unless-stopped -p 127.0.0.1:9901:9901 -v blog-data:/data \
  -e BLOG_TITLE="My Blog" \
  -e BLOG_PUBLIC_URL=https://blog.example.com \
  -e BLOG_ALLOWED_HOSTS=blog.example.com,127.0.0.1,localhost \
  blog

# the API token, for the MCP server
docker exec blog cat /data/api_token
```

Any setting from this page can be passed with `-e` (or `--env-file`). In the container `BLOG_HOST` is `0.0.0.0` so Docker can forward the port; the startup warning about listening without TLS is expected, and is why the example publishes the port on `127.0.0.1` only. If the proxy runs in another container on a Docker network instead, set `FORWARDED_ALLOW_IPS` to its address (see [Behind a Reverse Proxy](#behind-a-reverse-proxy)) and do not publish the port at all.

`docker run -it ... blog` with no password set asks for one, like a first start from a terminal. To back up while it runs:

```bash
docker exec blog python -c "import sqlite3; sqlite3.connect('/data/blog.db').backup(sqlite3.connect('/data/backup.db'))"
docker cp blog:/data/backup.db ./blog-backup.db
docker cp blog:/data/media ./blog-media-backup
docker cp blog:/data/attachments ./blog-attachments-backup
docker exec blog rm /data/backup.db
```

(`media` and `attachments` exist once something has been uploaded.)

---

## Deployment Checklist

Before putting the blog on a network other than your own computer:

1. **HTTPS.** Either a reverse proxy with a real certificate, or `BLOG_TLS_CERT`/`BLOG_TLS_KEY`. Never send the login or the API token over plain HTTP.
2. **A password**, set with `set-password` (or `BLOG_PASSWORD_HASH`) before starting it as a service or container.
3. **`BLOG_ALLOWED_HOSTS`** lists the public hostname, plus `127.0.0.1` if local tools use it.
4. **`BLOG_PUBLIC_URL`** set to the `https://` address, so links the API returns point there.
5. **`FORWARDED_ALLOW_IPS`** set to the proxy's address if the proxy is not on `127.0.0.1`.
6. **Upload limits** in the proxy at least as large as `BLOG_MAX_ATTACHMENT_MB`.
7. **`BLOG_PUBLIC`** left `false` unless strangers should read published posts.
8. **Backups** of `BLOG_DIR` (see below).
9. **The MCP server** given `BLOG_URL` and `BLOG_API_TOKEN` (see [Connecting the MCP Server](#connecting-the-mcp-server)), then checked with its `get_blog_info` tool.

---

## Backups

Everything is in `BLOG_DIR`. To back it up, copy the folder, or use SQLite's own tool for the database, which is safe to run while the blog is running:

```bash
sqlite3 ~/mcp-blog/blog.db ".backup '$HOME/blog-backup.db'"
cp -r ~/mcp-blog/media ~/blog-media-backup
cp -r ~/mcp-blog/attachments ~/blog-attachments-backup
```

To restore, stop the blog and put `blog.db`, `media/`, and `attachments/` back.

---

## Connecting the MCP Server

The [`blog_mcp`](../../README.md) server manages posts through the API. It needs the blog's address and API token, which it finds by itself when both run on the same computer with the default `BLOG_DIR`.

When the blog is hosted somewhere else (a server, a container, behind a proxy):

1. Where the blog runs, find its API token:

    ```bash
    python blog_mcp/blog/blog.py api-token     # says which file holds it, and how to read it
    docker exec blog cat /data/api_token       # in Docker
    ```

    `api-token` never prints the token itself, so it stays out of terminal scrollback and logs. The token is generated the first time it is needed and stays the same afterwards. To pick your own instead, set `BLOG_API_TOKEN` on the blog.

2. Where the MCP server runs, set:

    ```
    BLOG_URL=https://blog.example.com
    BLOG_API_TOKEN=<the token>
    ```

3. Ask the assistant to run `get_blog_info`. It reports `blog_running: true` and the blog's title when everything is connected; otherwise its message says what to fix (unreachable address, refused host name, rejected token, or a redirect from `http://` to `https://`).

The API token only works for the API; it cannot log in to the website or the editor. See that package's documentation for more.
