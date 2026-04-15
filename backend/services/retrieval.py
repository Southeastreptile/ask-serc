import logging
from dataclasses import dataclass

from google.cloud import discoveryengine_v1 as discoveryengine

import config

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    title: str
    snippet: str
    relevance_score: float


def search_knowledge_base(query: str, top_k: int = 5) -> list[RetrievalResult]:
    credentials = config.get_credentials()

    client = discoveryengine.SearchServiceClient(
        credentials=credentials,
    )

    serving_config = (
        f"projects/{config.GCP_PROJECT_ID}"
        f"/locations/{config.VERTEX_SEARCH_LOCATION}"
        f"/collections/default_collection"
        f"/dataStores/{config.VERTEX_SEARCH_DATA_STORE_ID}"
        f"/servingConfigs/default_search"
    )

    content_search_spec = discoveryengine.SearchRequest.ContentSearchSpec(
        snippet_spec=discoveryengine.SearchRequest.ContentSearchSpec.SnippetSpec(
            return_snippet=True,
        ),
        extractive_content_spec=discoveryengine.SearchRequest.ContentSearchSpec.ExtractiveContentSpec(
            max_extractive_answer_count=1,
        ),
    )

    request = discoveryengine.SearchRequest(
        serving_config=serving_config,
        query=query,
        page_size=top_k,
        content_search_spec=content_search_spec,
    )

    try:
        response = client.search(request)
    except Exception:
        logger.exception("Vertex AI Search query failed")
        return []

    results: list[RetrievalResult] = []
    for result in response.results:
        doc = result.document
        title = doc.derived_struct_data.get("title", "Untitled") if doc.derived_struct_data else "Untitled"

        snippet = ""
        snippets = doc.derived_struct_data.get("snippets", []) if doc.derived_struct_data else []
        if snippets:
            snippet = snippets[0].get("snippet", "")

        extractive = doc.derived_struct_data.get("extractive_answers", []) if doc.derived_struct_data else []
        if extractive:
            snippet = extractive[0].get("content", snippet)

        results.append(RetrievalResult(
            title=str(title),
            snippet=str(snippet),
            relevance_score=getattr(result, "relevance_score", 0.0) or 0.0,
        ))

    return results


def has_relevant_results(results: list[RetrievalResult]) -> bool:
    return any(r.relevance_score >= config.RELEVANCE_THRESHOLD for r in results)
