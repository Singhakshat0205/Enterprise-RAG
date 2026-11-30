# import logfire

# from app.agents.state import AgentState
# from app.services.retrieval.qdrant_service import search_enterprise_knowledge
# from app.services.retrieval.ranking_service import rerank_documents


# def retrieve_node(state: AgentState):
#     """
#     Performs vector search and semantic reranking for technical queries.
#     """
#     query = state["current_query"]

#     # Standard Retrieval Logic
#     with logfire.span("🔍 Knowledge Retrieval"):
#         logfire.info(f"Searching Qdrant for: {query}")
#         raw_results = search_enterprise_knowledge(query, limit=15)
#         logfire.info(f"Retrieved {len(raw_results)} candidates from Vector DB")

#         doc_contents = [doc["content"] for doc in raw_results]

#         with logfire.span("⚖️ Semantic Reranking"):
#             reranked_contents = rerank_documents(query, doc_contents, top_n=5)
#             logfire.info("Reranking complete. Kept top 5 most relevant chunks.")

#         formatted_docs = [f"CONTENT: {doc}" for doc in reranked_contents]

#     return {
#         "documents": formatted_docs,
#         "status": "Found technical context.",
#         "plan": state["plan"] + ["Context Retrieved"],
#     }

import json
import logfire

from app.agents.state import AgentState
from app.services.retrieval.qdrant_service import search_enterprise_knowledge
from app.services.retrieval.ranking_service import rerank_documents


def retrieve_node(state: AgentState):
    """Performs vector search and semantic reranking for technical queries."""
    query = state["current_query"]

    with logfire.span("🔍 Knowledge Retrieval"):
        logfire.info(f"Searching Qdrant for: {query}")
        raw_results = search_enterprise_knowledge(query, limit=15)
        logfire.info(f"Retrieved {len(raw_results)} candidates from Vector DB")

        doc_contents = [doc["content"] for doc in raw_results]

        with logfire.span("⚖️ Semantic Reranking"):
            reranked_contents = rerank_documents(
                query,
                doc_contents,
                top_n=5,
            )
            logfire.info("Reranking complete.")

        # Attach the original Qdrant metadata to each reranked result.
        metadata_by_content = {
            doc["content"]: doc
            for doc in raw_results
        }

        top_results = []
        for rank, content in enumerate(reranked_contents, start=1):
            metadata = metadata_by_content.get(content, {})
            top_results.append({
                "rank": rank,
                "source": metadata.get("source", "Unknown"),
                # This is Qdrant's score, not FlashRank's reranking score.
                "qdrant_score": metadata.get("score"),
                "content": content,
            })

        logfire.info(
            "Top reranked retrieval results",
            results_json=json.dumps(
                top_results,
                ensure_ascii=False,
                default=str,
            ),
        )

        formatted_docs = [
            f"CONTENT: {doc}"
            for doc in reranked_contents
        ]

    return {
        "documents": formatted_docs,
        "status": "Found technical context.",
        "plan": state["plan"] + ["Context Retrieved"],
    }