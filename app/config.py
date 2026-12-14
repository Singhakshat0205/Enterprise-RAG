import os

from dotenv import load_dotenv

load_dotenv(override=True)


class Settings:
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    JINA_API_KEY= os.getenv("JINA_API_KEY")
    QDRANT_URL = os.getenv("QDRANT_CLUSTER_ENDPOINT")
    QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
    QDRANT_COLLECTION = "enterprise_rag"

    # LiteLLM proxy connection used by app/client.py
    LITELLM_BASE_URL = os.getenv(
        "LITELLM_BASE_URL",
        "http://127.0.0.1:4000/v1",
    )
    LITELLM_API_KEY = (
        os.getenv("LITELLM_API_KEY")
        or os.getenv("LITELLM_MASTER_KEY")
    )
    LITELLM_MODEL = os.getenv("LITELLM_MODEL", "rag-primary")

    # LiteLLM's config.yaml uses this key to call Groq.
    # Keep it here only if other app code reads it too.
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")


settings = Settings()