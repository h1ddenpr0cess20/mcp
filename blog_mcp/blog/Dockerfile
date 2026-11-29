# The blog as a container. Build from this folder:
#   docker build -t blog .
# Its data (database, images, attachments, password hash, API token) lives in /data; keep it on a volume.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BLOG_DIR=/data \
    BLOG_HOST=0.0.0.0 \
    BLOG_PORT=9901

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY blog.py .
COPY blog_app ./blog_app

RUN useradd --system --uid 10001 --home-dir /app blog \
    && mkdir /data && chown blog:blog /data && chmod 700 /data
USER blog
VOLUME /data
EXPOSE 9901

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('BLOG_PORT', '9901'), timeout=4)"]

# `docker run ... blog` starts the blog; `docker run -it ... blog set-password` (or api-token) runs a command.
ENTRYPOINT ["python", "blog.py"]
