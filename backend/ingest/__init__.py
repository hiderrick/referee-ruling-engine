"""Scott Foster NBA Rule RAG - Phase 1 ingestion package."""

from .config import Config, load_config
from .models import RuleChunk

__all__ = ["Config", "load_config", "RuleChunk"]
