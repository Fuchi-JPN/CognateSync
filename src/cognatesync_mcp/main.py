"""Entry point for the CognateSync MCP server (stdio)."""

from __future__ import annotations


def run_server() -> None:
    from cognatesync_mcp.server import create_server

    server = create_server()
    server.run(transport="stdio")


def main() -> None:
    run_server()
