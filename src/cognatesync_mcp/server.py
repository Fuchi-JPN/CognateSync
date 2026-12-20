"""MCP server registration (agent mode, stdio)."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from cognatesync_mcp import tools


def create_server() -> MCPServer:
    """Create the MCP server with the seven agent-mode tools."""
    server = MCPServer(
        name="cognatesync",
        instructions=(
            "CognateSync agent-mode tools. Work only in the English source tree. "
            "All responses are English; localized assets are never returned."
        ),
    )
    server.tool(
        name="session_start",
        description="Return the English rules, glossary terms, allowed paths, and constraints.",
    )(tools.session_start)
    server.tool(
        name="lookup_term",
        description="Look up English terminology and identifier suggestions.",
    )(tools.lookup_term)
    server.tool(
        name="classify_string",
        description="Classify a string as translate, skip, or review-required.",
    )(tools.classify_string)
    server.tool(
        name="register_ui_string",
        description="Register a new English UI string in the source message catalog.",
    )(tools.register_ui_string)
    server.tool(
        name="audit_working_tree",
        description="Audit the English source tree and return English violations.",
    )(tools.audit_working_tree)
    server.tool(
        name="precommit_check",
        description="Run the fast pre-commit audit on the working tree.",
    )(tools.precommit_check)
    server.tool(
        name="report_violations",
        description="Return detailed English violation reports, optionally filtered.",
    )(tools.report_violations)
    return server
