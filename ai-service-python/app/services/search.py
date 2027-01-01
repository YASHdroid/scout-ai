from urllib.parse import urlparse

from tavily import TavilyClient
from app.core.config import TAVILY_API_KEY

tavily = TavilyClient(api_key=TAVILY_API_KEY)

ACADEMIC_DOMAINS = [
    "arxiv.org", "aclanthology.org", "openreview.net", "proceedings.neurips.cc",
    "proceedings.mlr.press", "dl.acm.org", "ieeexplore.ieee.org", "nature.com",
    "science.org", "link.springer.com", "pmc.ncbi.nlm.nih.gov", "semanticscholar.org",
]
LOW_QUALITY = ["pinterest.", "quora.com", "reddit.com", "facebook.com", "tiktok.com", "youtube.com"]


def quality(url: str) -> int:
    host = (urlparse(url).hostname or "").lower()
    if any(host == d or host.endswith("." + d) for d in ACADEMIC_DOMAINS):
        return 2
    if host.endswith((".edu", ".gov", ".ac.in", ".ac.uk")):
        return 2
    if any(d in host for d in LOW_QUALITY):
        return 0
    return 1


def web_search(query: str, max_results: int = 5, academic: bool = False):
    options = {"max_results": max_results, "search_depth": "advanced",
               "include_raw_content": True}
    if academic:
        options["include_domains"] = ACADEMIC_DOMAINS
    response = tavily.search(query, **options)

    results = []
    for item in response.get("results", []):
        url = item.get("url") or ""
        if not url or quality(url) == 0:
            continue
        snippet = item.get("content") or ""
        raw = item.get("raw_content") or ""
        # The snippet is the relevant part; raw page text adds context.
        results.append({**item, "content": (snippet + "\n" + raw[:4000]).strip(),
                        "raw_content": None})
    return results
