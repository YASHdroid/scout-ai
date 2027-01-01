from app.rag import research_executor, research_verifier
from app.rag.chunker import chunk_text
from app.services import papers


def test_chunks_overlap():
    chunks = chunk_text("".join(str(i % 10) for i in range(2000)))
    assert chunks[0][-200:] == chunks[1][:200]


def test_arxiv_feed_is_parsed():
    xml = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
    <id>http://arxiv.org/abs/2501.01880v1</id><title>A  Title</title>
    <published>2024-12-27T00:00:00Z</published><summary>Sum</summary></entry></feed>"""
    paper = papers.parse_feed(xml)[0]
    assert paper["url"] == "https://arxiv.org/abs/2501.01880v1"
    assert paper["title"] == "A Title" and paper["year"] == "2024"


def test_arxiv_links_share_one_id():
    for url in ("https://arxiv.org/abs/2501.01880v1", "https://arxiv.org/pdf/2501.01880.pdf",
                "https://arxiv.org/html/2501.01880v2"):
        assert papers.arxiv_id(url) == "2501.01880"
    assert papers.arxiv_id("https://example.com/abs/1") is None


def test_verifier_reads_arxiv_pdfs(monkeypatch):
    monkeypatch.setattr(research_verifier, "read_paper", lambda i: "full text")
    extracted, failed = research_verifier.extract_original_sources(["https://arxiv.org/abs/2501.01880"])
    assert list(extracted.values()) == ["full text"] and failed == []


def test_paper_queries_are_not_crowded_out(monkeypatch):
    def fake(query, max_results, academic):
        return [{"title": query, "url": f"https://{query}.com/{i}", "content": "c"} for i in range(5)]
    monkeypatch.setattr(research_executor, "web_search", fake)
    monkeypatch.setattr(papers, "search_papers", lambda queries: [])
    data = research_executor.execute_research_plan(
        {"web_search_queries": ["a", "b"], "paper_search_queries": ["p"]})
    assert "p" in [s["title"] for s in data["sources"][:3]]
