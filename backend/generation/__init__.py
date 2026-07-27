"""Phase 5 generation package: disk cache, citation check, confidence/refusal.

Intentionally light: importing this package must not import Groq, Chroma, or the
FastAPI app. Import the concrete helpers (`generation.cache`, `generation.
citation_check`, `generation.confidence`) explicitly.
"""
