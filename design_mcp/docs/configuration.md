# Configuration

How to install, run, and connect the Design MCP server to an MCP client.

---

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Running the Server](#running-the-server)
- [Printer Profile](#printer-profile)
- [Design Defaults](#design-defaults)
- [Output and File Server](#output-and-file-server)
- [Transport Options](#transport-options)
- [Connecting to an MCP Client](#connecting-to-an-mcp-client)
- [Opening Exports in the Slicer](#opening-exports-in-the-slicer)

---

## Requirements

- Python 3.10 or later
- Linux, macOS, or Windows. `manifold3d`, `numpy`, and `matplotlib` all ship prebuilt wheels, so nothing needs compiling.
- No GPU, network access, or API key

---

## Installation

```bash
cd mcp
python -m venv .venv && source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r design_mcp/requirements.txt
```

---

## Running the Server

```bash
python design_mcp/server.py
```

From a terminal it serves HTTP at `http://127.0.0.1:9930/mcp`. Started by a client over a pipe, it uses stdio.

---

## Printer Profile

The printability check and plate layout use these settings. The defaults are a Bambu Lab P1S.

| Variable | Default | Description |
|---|---|---|
| `PRINTER_NAME` | `Bambu Lab P1S` | Name shown in reports |
| `PRINTER_BED_X` | `256` | Build width in mm |
| `PRINTER_BED_Y` | `256` | Build depth in mm |
| `PRINTER_BED_Z` | `256` | Build height in mm |
| `PRINTER_NOZZLE` | `0.4` | Nozzle diameter in mm |

Some other common build volumes: Bambu Lab X1C and P1P `256 x 256 x 256`, A1 `256 x 256 x 256`, A1 mini `180 x 180 x 180`, Prusa MK4 `250 x 210 x 220`, Ender 3 V3 `220 x 220 x 250`. Check your printer's spec sheet.

---

## Design Defaults

| Variable | Default | Description |
|---|---|---|
| `DESIGN_CLEARANCE` | `0.2` | Default gap in mm for `create_joint` and `create_enclosure` |
| `DESIGN_MAX_PARTS` | `200` | Parts the workspace holds at once |
| `DESIGN_MAX_TRIANGLES` | `2000000` | Largest mesh one part may have; stops a runaway pattern from exhausting memory |

---

## Output and File Server

| Variable | Default | Description |
|---|---|---|
| `FILES_DIR` | `~/mcp-files` | Where exports are saved |
| `FILE_SERVER_HOST` | `127.0.0.1` | File server bind address |
| `FILE_SERVER_PORT` | `9931` | File server port |

Exports are served at `http://<host>:<port>/files/<file_id>/content` with the `model/3mf` or `model/stl` type, and are never deleted automatically. `FILES_DIR` is the same folder the other servers in this collection use, so one setting covers them all.

---

## Transport Options

The active transport is set in the `__main__` block of `server.py`. When started from a terminal it uses HTTP; when started by a client over a pipe it uses stdio.

### HTTP

```python
mcp.run(transport="http", host="127.0.0.1", port=9930, path="/mcp")
```

Server listens at `http://127.0.0.1:9930/mcp`.

### stdio

```python
mcp.run()
```

---

## Connecting to an MCP Client

### Option A: stdio

```json
{
  "mcpServers": {
    "design": {
      "command": "/absolute/path/to/mcp/.venv/bin/python",
      "args": ["/absolute/path/to/mcp/design_mcp/server.py"]
    }
  }
}
```

### Option B: HTTP

```bash
python design_mcp/server.py
```

Point your client at:

```
http://127.0.0.1:9930/mcp
```

### LM Studio

In LM Studio, open the Program tab, choose **Install > Edit mcp.json**, and add either entry above under `mcpServers`. For the HTTP server:

```json
{
  "mcpServers": {
    "design": {
      "url": "http://127.0.0.1:9930/mcp"
    }
  }
}
```

Pick a model with tool-use support. A system prompt helps a small model keep its bearings, for example: "You design parts for a 3D printer. All sizes are in millimeters. Check printability before exporting."

### Subagent MCP

To let local sub-agents from `subagent_mcp` design parts, add the server to its pool:

```
SUBAGENT_MCP_SERVERS=design=http://127.0.0.1:9930/mcp
```

Do not expose the server to the public internet without additional authentication. `import_mesh` reads any file path it is given.

---

## Opening Exports in the Slicer

- **Bambu Studio** and **OrcaSlicer**: File > Import (Ctrl+I), or open the `.3mf` directly. Each part arrives as its own object, already on the plate and in millimeters. Choose the printer, filament, and process, then slice.
- On Linux, `xdg-open <path>` opens the file in whichever slicer is set to handle `.3mf`.
- Use STL for slicers or services that don't take 3MF; it carries no part names.
