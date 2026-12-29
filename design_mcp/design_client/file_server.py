import hashlib
import json
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Python's table doesn't know the 3D print formats yet.
mimetypes.add_type("model/3mf", ".3mf")
mimetypes.add_type("model/stl", ".stl")


class FileServer:
    """Local HTTP file server for serving exported design files."""

    def __init__(
        self,
        files_dir: str | None = None,
        host: str | None = None,
        port: int | None = None,
    ):
        self.files_dir = Path(
            files_dir or os.path.expanduser(os.getenv("FILES_DIR", "~/mcp-files"))
        )
        self.host = host if host is not None else os.getenv("FILE_SERVER_HOST", "127.0.0.1")
        self.port = port if port is not None else int(os.getenv("FILE_SERVER_PORT", "9931"))
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self._file_map: dict[str, dict] = {}
        self._server: HTTPServer | None = None

    @staticmethod
    def make_file_id(local_path: str) -> str:
        digest = hashlib.md5(local_path.encode()).hexdigest()[:16]
        return f"file_{digest}"

    def register(self, local_path: str, filename: str, size: int) -> dict:
        """Register a downloaded file and return metadata with a URL."""
        mime_type, _ = mimetypes.guess_type(filename)
        mime_type = mime_type or "application/octet-stream"
        file_id = self.make_file_id(local_path)

        self._file_map[file_id] = {
            "path": local_path,
            "filename": filename,
            "mime_type": mime_type,
            "size": size,
        }

        return {
            "file_id": file_id,
            "filename": filename,
            "size": size,
            "mime_type": mime_type,
            "url": f"http://{self.host}:{self.port}/files/{file_id}/content",
        }

    def start(self):
        """Start the HTTP file server in a daemon thread."""
        file_map = self._file_map
        files_dir = self.files_dir

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.lstrip("/")

                # /files/<file_id>/content
                if path.startswith("files/") and path.endswith("/content"):
                    file_id = path[len("files/"):-len("/content")]
                    entry = file_map.get(file_id)
                    if not entry or not os.path.exists(entry["path"]):
                        self.send_error(404)
                        return
                    with open(entry["path"], "rb") as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", entry["mime_type"])
                    self.send_header("Content-Disposition",
                                     f'inline; filename="{entry["filename"]}"')
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

                # /files/<file_id>  (metadata)
                elif path.startswith("files/"):
                    file_id = path[len("files/"):]
                    entry = file_map.get(file_id)
                    if not entry:
                        self.send_error(404)
                        return
                    body = json.dumps({
                        "id": file_id,
                        "filename": entry["filename"],
                        "mime_type": entry["mime_type"],
                        "bytes": entry["size"],
                    }).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                # /<filename>  (legacy direct path)
                else:
                    # Confine the lookup to files_dir: normalise the candidate
                    # first, then require it to sit under the served directory
                    # so a crafted path cannot escape it.
                    base_dir = os.path.realpath(str(files_dir))
                    local_path = os.path.realpath(
                        os.path.join(base_dir, os.path.basename(path))
                    )
                    if not local_path.startswith(base_dir + os.sep):
                        self.send_error(404)
                        return
                    if not os.path.exists(local_path):
                        self.send_error(404)
                        return
                    mime_type, _ = mimetypes.guess_type(local_path)
                    # A CR/LF in a header value would let the response be split.
                    content_type = (mime_type or "application/octet-stream").replace("\r", "").replace("\n", "")
                    with open(local_path, "rb") as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

            def log_message(self, *args, **kwargs):
                pass

        self._server = HTTPServer((self.host, self.port), _Handler)
        thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        thread.start()
