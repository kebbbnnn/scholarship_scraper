"""LLM client and structured scholarship extraction powered by kebbbnnn/ghost."""

from scholarship_scraper.llm.client import (
    GhostGeminiClient,
    LlmClient,
    LlmError,
    LlmRateLimitError,
)
from scholarship_scraper.llm.extractor import (
    CandidateLink,
    PageExtractionResult,
    PageExtractor,
    ResolvedNextLink,
    canonicalize_crawl_url,
    extract_candidate_links,
    extract_condensed_page_text,
    is_same_site_url,
)

__all__ = [
    "CandidateLink",
    "GhostGeminiClient",
    "LlmClient",
    "LlmError",
    "LlmRateLimitError",
    "PageExtractionResult",
    "PageExtractor",
    "ResolvedNextLink",
    "canonicalize_crawl_url",
    "extract_candidate_links",
    "extract_condensed_page_text",
    "is_same_site_url",
]
