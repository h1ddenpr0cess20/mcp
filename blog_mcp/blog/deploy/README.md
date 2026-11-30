# Public blog on your own machine (Docker + Cloudflare Tunnel)

Runs the blog and a Cloudflare Tunnel connector side by side. No router ports are opened, and Cloudflare provides HTTPS. Published posts are public; drafts, the editor, and the API stay behind your login.

## One-time setup

1. **Get a hostname.** Add a domain to a free Cloudflare account (or use one you already have there). Quick tunnels (`trycloudflare.com`) change on every restart, so they're only good for testing.
2. **Create the tunnel.** In Cloudflare, go to Zero Trust > Networks > Tunnels > Create a tunnel > Cloudflared. Copy the tunnel **token**. Under *Public Hostname*, add `blog.yourdomain.com` with service **HTTP** and URL `blog:9901`.
3. **Configure.**
   ```bash
   cd blog_mcp/blog/deploy
   cp .env.example .env
   docker run --rm -it "$(docker build -q ..)" hash-password
   ```
   Paste the hash into `.env` as `BLOG_PASSWORD_HASH='...'` (single quotes), then fill in your hostname and `TUNNEL_TOKEN`.
4. **Start.**
   ```bash
   docker compose up -d
   ```
   Visit `https://blog.yourdomain.com` and log in as `owner`.

## Operating it

```bash
docker compose logs -f              # watch both services
docker compose pull && docker compose up -d --build   # update
docker compose exec blog cat /data/api_token          # API token for an MCP server
```

A local MCP server can reach the blog at `http://127.0.0.1:9901` with that token.

## Back up

Data lives in the `blog-data` volume. See "Running in Docker" in [`../docs/configuration.md`](../docs/configuration.md) for the backup commands (use `docker compose exec blog ...`). Run them on a schedule; it's your only copy.

## Notes

- Keep it to one blog container; it uses SQLite.
- Optional hardening: add a Cloudflare Access policy on `blog.yourdomain.com/admin*` and `/login*`, or a rate-limit rule, for an extra layer.
- The blog is offline whenever this machine is.
