"""Multi-platform agent packages for Document_AI.

Each sub-package corresponds to a Zepth platform variant:
  core/   — Zepth Core (Supabase + Express :4000)
  vec/    — ZepthVector (MongoDB) — future use
  edge/   — ZepthEdge (PostgreSQL) — future use

Agent naming convention: {prefix}_{module}, e.g. core_document_register.
"""
