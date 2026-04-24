"""ZepthVector (MongoDB) placeholder tools — not yet implemented.

When building ZepthVector agents, create a new module alongside this file
following the same pattern as platforms/core/tools/doc_register.py.
Agent naming convention: vec_{module}, e.g. vec_document_register.
"""

from langchain_core.tools import BaseTool


def create_vec_placeholder_tools(auth, base_url: str, **kwargs) -> list[BaseTool]:
    """Placeholder factory for future ZepthVector agents."""
    return []
