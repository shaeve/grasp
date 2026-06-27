"""Document parsers returning a normalized DocTree (ARCHITECTURE.md §5)."""

from ingestion.parsers.base import DocTree, Parser, Section, walk
from ingestion.parsers.txt import TxtParser

__all__ = ["DocTree", "Parser", "Section", "TxtParser", "walk"]
