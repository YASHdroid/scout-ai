"""Search arXiv and read the full text of the matching papers."""
import json
import logging
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
import pymupdf

from app.rag.embeddings import create_embedding, create_embeddings
from app.services.llm import chat_completion

logger = logging.getLogger(__name__)

ATOM = "{http://www.w3.org/2005/Atom}"
MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_TEXT = 60_000  # characters read per paper


def _get(url: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "scout-research/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Response is too large.")
    return data


def parse_feed(xml: bytes) -> list[dict]:
    papers = []
    for entry in ET.fromstring(xml).findall(f"{ATOM}entry"):
        link = (entry.findtext(f"{ATOM}id") or "").strip()
        if "/abs/" not in link:
            continue
        paper_id = link.split("/abs/")[1]
        papers.append({
            "id": paper_id,
            "url": f"https://arxiv.org/abs/{paper_id}",
            "title": " ".join((entry.findtext(f"{ATOM}title") or "").split()),
            "year": (entry.findtext(f"{ATOM}published") or "")[:4],
            "content": " ".join((entry.findtext(f"{ATOM}summary") or "").split()),
        })
    return papers


def arxiv_id(url: str) -> str | None:
    """The paper id, without version, for any arXiv abs, pdf or html link."""
    match = re.search(r"arxiv\.org/(?:abs|pdf|html)/([\w./-]+?)(?:v\d+)?(?:\.pdf)?/?$", url)
    return match.group(1) if match else None


@lru_cache(maxsize=32)
def read_paper(paper_id: str) -> str:
    """Full text of a paper. Failures raise, so they are not cached."""
    data = _get(f"https://arxiv.org/pdf/{paper_id}", MAX_PDF_BYTES)
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text() for page in pdf).split())
    # Drop the bibliography so it is not mistaken for findings.
    cut = text.rfind("References")
    if cut > len(text) // 2:
        text = text[:cut]
    return text[:MAX_TEXT]


def _read_full_text(paper: dict) -> dict:
    """Add the PDF text to the abstract. Keep the abstract alone on failure."""
    try:
        text = read_paper(arxiv_id(paper["url"]))
        return {**paper, "content": paper["content"] + " " + text, "full_text": True}
    except Exception:
        logger.warning("Could not read %s; using its abstract", paper["url"], exc_info=True)
        return {**paper, "full_text": False}


def search_papers(keyword_queries: list[str], limit: int = 4) -> list[dict]:
    found = []
    for index, keywords in enumerate(keyword_queries):
        words = [w for w in keywords.replace('"', " ").split() if len(w) > 1][:5]
        if not words:
            continue
        if index:
            time.sleep(3)  # arXiv asks for 3 seconds between API requests
        params = urllib.parse.urlencode({
            "search_query": " AND ".join(f"all:{w}" for w in words),
            "max_results": limit,
            "sortBy": "relevance",
        })
        try:
            found.append(parse_feed(_get(f"https://export.arxiv.org/api/query?{params}", 2_000_000)))
        except Exception:
            logger.warning("arXiv search failed for %r", keywords, exc_info=True)

    # Take results from each query in turn, without duplicates.
    unique = {}
    for rank in range(limit):
        for results in found:
            if rank < len(results):
                unique.setdefault(results[rank]["id"], results[rank])

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(_read_full_text, list(unique.values())[:limit]))


def paper_queries(question: str) -> list[str]:
    """Turn a question into short keyword searches for arXiv."""
    try:
        reply = chat_completion(
            [{"role": "system", "content":
              'Give two arXiv keyword searches of 2 to 4 words each for this question. '
              'Reply as JSON: {"queries": ["...", "..."]}'},
             {"role": "user", "content": question}],
            json_mode=True,
        )
        queries = [q for q in json.loads(reply)["queries"] if isinstance(q, str)]
        return queries[:2] or [question]
    except Exception:
        logger.warning("Could not build paper queries", exc_info=True)
        return [question]


def relevant_passages(question: str, text: str, size: int = 800, keep: int = 3) -> str:
    """Pick the passages closest to the question, not just the start of the text."""
    chunks = [text[i:i + size] for i in range(0, len(text), size - 100)]
    if len(chunks) <= keep:
        return text
    try:
        vectors = np.asarray(create_embeddings(chunks))
        target = np.asarray(create_embedding(question))
        scores = vectors @ target / (np.linalg.norm(vectors, axis=1) * np.linalg.norm(target) + 1e-9)
        best = sorted(np.argsort(scores)[::-1][:keep])
    except Exception:
        logger.warning("Passage ranking failed; using the start of the text", exc_info=True)
        best = range(keep)
    return "\n...\n".join(chunks[i] for i in best)
