"""Bundled read-only MCP server, started by WOOD using isolated Python."""
from pathlib import Path
import sys

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.developer.source import project_root, scan

server = FastMCP("WOOD project inspector")


@server.tool()
def project_summary() -> dict:
    """Count source files by extension and list top-level project entries."""
    data = scan(project_root(Path.cwd()))
    return dict(files=len(data["files"]), extensions=dict(data["counts"]),
                entries=sorted({p.split("/")[0] for p in data["files"]})[:100],
                truncated=data["truncated"])


@server.tool()
def find_references(query: str) -> list:
    """Find literal references in source files, with paths and line numbers."""
    if not query.strip() or len(query)>120:
        raise ValueError("Enter 1–120 characters.")
    return scan(project_root(Path.cwd()),query)["matches"]


if __name__ == "__main__":
    server.run(transport="stdio")
