"""ZepthEdge (PostgreSQL) placeholder tools — not yet implemented.

When building ZepthEdge agents, create a new module alongside this file
following the same pattern as platforms/core/tools/doc_register.py.
Agent naming convention: edge_{module}, e.g. edge_document_register.
"""

from langchain_core.tools import BaseTool


def create_edge_placeholder_tools(auth, base_url: str, **kwargs) -> list[BaseTool]:
    """Placeholder factory for future ZepthEdge agents."""
    return []
