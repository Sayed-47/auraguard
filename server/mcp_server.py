"""AuraGuard MCP server — baby-monitor state, events, history, AI insights,
and documentation retrieval for AI agents, over the Model Context Protocol.

Run (stdio transport, read-only by default):

    python -m server.mcp_server --db server/data/auraguard-uno-room-v1-live.sqlite3

Permissions: set ``AURAGUARD_MCP_PERMISSIONS=full`` to enable the
``acknowledge_alerts`` control tool; every other tool is read-only and always
available. Requires the ``mcp`` package (``pip install -r server/requirements-mcp.txt``).
The gateway/dashboard keeps working unchanged — this server reads the same
SQLite session database and the project docs.
"""

from __future__ import annotations

import argparse
from typing import Any

from mcp.server.fastmcp import FastMCP

try:
    from server.mcp_tools import ToolBox
except ImportError:  # server/ on sys.path
    from mcp_tools import ToolBox

mcp = FastMCP("auraguard")
_box: ToolBox | None = None


def toolbox() -> ToolBox:
    global _box
    if _box is None:
        _box = ToolBox.from_database("server/data/auraguard-uno-room-v1-live.sqlite3")
    return _box


def configure(box: ToolBox) -> None:
    """Inject a prepared ToolBox (used by tests and by main())."""
    global _box
    _box = box


@mcp.tool()
def get_baby_status() -> dict[str, Any]:
    """Current monitor state: connection, armed/alarm flags, wander/link state, receiver counters."""
    return toolbox().get_baby_status()


@mcp.tool()
def list_events(limit: int = 50) -> list[dict[str, Any]]:
    """Recent receiver/AI events (falls, cry alerts, wander warnings, connections), newest first."""
    return toolbox().list_events(limit)


@mcp.tool()
def get_history(limit: int = 120) -> list[dict[str, Any]]:
    """Retained numeric history (acceleration, sound level) for compatible integrations."""
    return toolbox().get_history(limit)


@mcp.tool()
def export_events_csv(limit: int = 2000) -> str:
    """All retained events as CSV (timestamp, type, severity, title, detail, acknowledged)."""
    return toolbox().export_events_csv(limit)


@mcp.tool()
def get_ai_insights() -> dict[str, Any]:
    """Model metadata for the on-device classifiers (classes, features) and fusion/range thresholds."""
    return toolbox().get_ai_insights()


@mcp.tool()
def search_auraguard_docs(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """BM25 search over the project's Markdown docs (setup, protocol, AI pipeline)."""
    return toolbox().search_auraguard_docs(query, limit)


@mcp.tool()
def ask_auraguard(question: str, limit: int = 6) -> dict[str, Any]:
    """Grounded Q&A: answers from the project docs AND recent receiver events,
    with citations. Uses the care model router when AURAGUARD_LLM_API_KEY and
    AURAGUARD_LLM_MODELS are set, else AURAGUARD_ASK_LLM_URL/MODEL. Otherwise
    an honest extractive answer composed from cited sources."""
    return toolbox().ask_auraguard(question, limit)


@mcp.tool()
def get_risk_summary(scenario: str = "normal_night") -> dict[str, Any]:
    """Risk score for a labelled synthetic scenario. This is not a connected infant."""
    return toolbox().get_risk_summary(scenario)


@mcp.tool()
def get_action_card(scenario: str = "normal_night") -> dict[str, Any]:
    """Deterministic caregiver card for a labelled synthetic scenario, with bullet citations."""
    return toolbox().get_action_card(scenario)


@mcp.tool()
def get_24h_report(scenario: str = "normal_night") -> dict[str, Any]:
    """24-hour handoff report for a labelled synthetic scenario."""
    return toolbox().get_24h_report(scenario)


@mcp.tool()
def get_eval_summary() -> dict[str, Any]:
    """Selected evaluation defaults and the report timestamp. Does not rerun the eval."""
    return toolbox().get_eval_summary()


@mcp.tool()
def acknowledge_alerts() -> dict[str, Any]:
    """Permission-gated: acknowledge active alerts. Requires AURAGUARD_MCP_PERMISSIONS=full
    and a control-capable protocol; otherwise returns a structured error."""
    return toolbox().acknowledge_alerts()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="server/data/auraguard-uno-room-v1-live.sqlite3", help="Session SQLite database to read")
    parser.add_argument("--protocol", default="uno-room-v1")
    args = parser.parse_args()
    configure(ToolBox.from_database(args.db, protocol=args.protocol))
    mcp.run()


if __name__ == "__main__":
    main()
