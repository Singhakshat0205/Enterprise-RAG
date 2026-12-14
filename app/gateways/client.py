import logfire
from langchain_openai import ChatOpenAI

from app.config import settings


def get_langchain_llm(feature: str = "rag") -> ChatOpenAI:
    """Return a LangChain client that sends requests through LiteLLM."""

    return ChatOpenAI(
        api_key=settings.LITELLM_API_KEY,
        base_url=settings.LITELLM_BASE_URL,
        model=settings.LITELLM_MODEL,  # for example: "rag-primary"
        temperature=0,
        include_response_headers=True,
        extra_body={
            "metadata": {
                "tags": [feature],
                "feature": feature,
                "environment": "production",
            }
        },
    )


# Keeps compatibility with: from app.client import llm
llm = get_langchain_llm()


def extract_cache_status(response) -> str:
    """Infer cache status from LiteLLM's cache-key response header."""

    metadata = getattr(response, "response_metadata", {}) or {}
    headers = metadata.get("headers", {}) or {}

    cache_key = next(
        (
            value
            for name, value in headers.items()
            if name.lower() == "x-litellm-cache-key"
        ),
        None,
    )

    status = "HIT" if cache_key else "MISS"
    logfire.info("LiteLLM response cache", cache_status=status)
    return status