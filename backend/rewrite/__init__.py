"""SpyGlass's offline editing API."""
from .advisor import suggest
from .paraphraser import paraphrase

__all__ = ["paraphrase", "suggest"]
