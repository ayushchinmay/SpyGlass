"""SpyGlass's offline editing API."""
from .advisor import suggest
from .paraphraser import check_connection, paraphrase

__all__ = ["check_connection", "paraphrase", "suggest"]
