
import logging

from app.services import papers
from app.services.search import quality, web_search

logger = logging.getLogger(__name__)


def execute_research_plan(
    plan: dict,
    max_results_per_query: int = 5
) -> dict:

    sources_by_url = {}
    executed_queries = []
    failed_queries = []

    ranked_lists = []

    search_groups = [
        (
            "web",
            plan.get("web_search_queries", []),
            5
        ),
        (
            "paper_discovery",
            plan.get("paper_search_queries", []),
            4
        )
    ]

    for search_type, queries, max_queries in search_groups:

        if not isinstance(queries, list):
            continue

        for query in queries[:max_queries]:

            if not isinstance(query, str) or not query.strip():
                continue

            try:
                results = web_search(
                    query=query.strip(),
                    max_results=max_results_per_query,
                    academic=search_type == "paper_discovery",
                )

                executed_queries.append(query)

                ranked_lists.append([])

                for result in results:
                    title = result.get("title") or "Untitled source"
                    url = result.get("url") or ""
                    content = result.get("content") or ""

                    key = (
                        url.strip().rstrip("/").lower()
                        if url
                        else f"{title.lower()}|{content[:100].lower()}"
                    )

                    if key not in sources_by_url:
                        sources_by_url[key] = {
                            "title": title,
                            "url": url,
                            "content": content,
                            "found_via": []
                        }

                    ranked_lists[-1].append(key)
                    sources_by_url[key]["found_via"].append({
                        "search_type": search_type,
                        "query": query
                    })

            except Exception:
                logger.exception(
                    "Research search failed for query: %s",
                    query
                )

                failed_queries.append({
                    "query": query,
                    "search_type": search_type
                })

    # Take one result per query in turn, so later (paper) queries are not
    # cut off by the source limit. Academic domains go first in each turn.
    ordered = []
    for rank in range(max((len(r) for r in ranked_lists), default=0)):
        turn = [r[rank] for r in ranked_lists if rank < len(r)]
        turn.sort(key=lambda k: -quality(sources_by_url[k]["url"]))
        ordered.extend(k for k in turn if k not in ordered)

    sources = [sources_by_url[key] for key in ordered]

    # Papers read in full from arXiv go first, ahead of web results.
    question = plan.get("research_goal") or " ".join(plan.get("sub_questions", []))
    found = []
    if question:
        for paper in papers.search_papers(papers.paper_queries(question)):
            found.append({
                "title": paper["title"],
                "url": paper["url"],
                "content": papers.relevant_passages(question, paper["content"]),
                "found_via": [{"search_type": "paper_discovery", "query": question}],
            })

    seen = {papers.arxiv_id(paper["url"]) for paper in found}
    for source in sources:
        paper_id = papers.arxiv_id(source["url"])
        if paper_id is None or paper_id not in seen:
            found.append(source)
            seen.add(paper_id)
    sources = found

    return {
        "research_goal": plan.get("research_goal", ""),
        "sub_questions": plan.get("sub_questions", []),
        "sources": sources,
        "queries_executed": len(executed_queries),
        "source_count": len(sources),
        "failed_queries": failed_queries
    }
