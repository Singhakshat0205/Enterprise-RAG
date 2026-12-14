# import logfire
# import requests
# from tenacity import before_sleep_log, retry, stop_after_attempt, wait_exponential

# from app.config import settings

# BATCH_SIZE = 64
# _EMBEDDING_DIM = 1024
# _JINA_EMBEDDING_URL = "https://api.jina.ai/v1/embeddings"
# _JINA_MODEL = "jina-embeddings-v3"
# _FALLBACK_MODEL = "mixedbread-ai/mxbai-embed-large-v1"

# _active_model = None
# _model_type: str | None = None  # "jina" or "fallback"


# # ── Model initialisation ───────────────────────────────────────────────────────


# def _load_fallback():
#     """Load the local mxbai fallback model."""
#     from sentence_transformers import SentenceTransformer

#     logfire.info(f"Loading fallback embedding model ({_FALLBACK_MODEL}, {_EMBEDDING_DIM}-dim).")
#     return SentenceTransformer(_FALLBACK_MODEL)


# def _probe_jina_api() -> bool:
#     """Verify the Jina Embeddings API is reachable with the configured key."""
#     if not settings.JINA_API_KEY:
#         logfire.info("JINA_API_KEY not set — will use local fallback embeddings.")
#         return False

#     try:
#         response = requests.post(
#             _JINA_EMBEDDING_URL,
#             headers={
#                 "Authorization": f"Bearer {settings.JINA_API_KEY}",
#                 "Content-Type": "application/json",
#             },
#             json={
#                 "model": _JINA_MODEL,
#                 "task": "retrieval.query",
#                 "normalized": True,
#                 "input": ["probe"],
#             },
#             timeout=30,
#         )
#         response.raise_for_status()
#         payload = response.json()
#         if not payload.get("data"):
#             raise RuntimeError("Jina API returned empty data")
#         logfire.info("Jina Embeddings API ready (jina-embeddings-v3, 1024-dim).")
#         return True
#     except Exception as e:
#         logfire.warning(f"Jina Embeddings API probe failed: {e}. Will use local fallback embeddings.")
#         return False


# def _init():
#     """Initialise embedding provider once per process. Called lazily on first use."""
#     global _active_model, _model_type
#     if _active_model is not None or _model_type is not None:
#         return

#     if _probe_jina_api():
#         _active_model = None  # Jina API is stateless; no local model to keep
#         _model_type = "jina"
#     else:
#         _active_model = _load_fallback()
#         _model_type = "fallback"


# # ── Public helpers ─────────────────────────────────────────────────────────────


# def get_embedding_dim() -> int:
#     """Return the vector dimension for the active model."""
#     _init()
#     return _EMBEDDING_DIM


# # ── Jina API embedding ─────────────────────────────────────────────────────────


# @retry(
#     stop=stop_after_attempt(3),
#     wait=wait_exponential(multiplier=1, min=1, max=5),
#     reraise=True,
#     before_sleep=before_sleep_log(logfire, "warning"),
# )
# def _embed_jina_batch(texts: list[str], task: str) -> list[list[float]]:
#     """Call the Jina Embeddings API for a single batch."""
#     response = requests.post(
#         _JINA_EMBEDDING_URL,
#         headers={
#             "Authorization": f"Bearer {settings.JINA_API_KEY}",
#             "Content-Type": "application/json",
#         },
#         json={
#             "model": _JINA_MODEL,
#             "task": task,
#             "normalized": True,
#             "input": texts,
#         },
#         timeout=60,
#     )
#     response.raise_for_status()
#     payload = response.json()

#     results = payload.get("data", [])
#     # Sort by index because the API may not preserve order in rare cases
#     results_sorted = sorted(results, key=lambda x: x.get("index", 0))
#     return [item["embedding"] for item in results_sorted]


# def _embed_jina(texts: list[str], task: str) -> list[list[float]]:
#     """Embed texts via the Jina API in batches with retry."""
#     all_embeddings: list[list[float]] = []
#     for i in range(0, len(texts), BATCH_SIZE):
#         batch = texts[i : i + BATCH_SIZE]
#         with logfire.span("Embed batch via Jina API", start=i, size=len(batch)):
#             embeddings = _embed_jina_batch(batch, task)
#             all_embeddings.extend(embeddings)
#     return all_embeddings


# # ── Fallback embedding ─────────────────────────────────────────────────────────


# def _embed_fallback_batch(texts: list[str]) -> list[list[float]]:
#     """Embed texts using the local mxbai model."""
#     embeddings = _active_model.encode(texts, show_progress_bar=False)
#     return embeddings.tolist()


# def _embed_fallback(texts: list[str]) -> list[list[float]]:
#     """Embed texts via the local fallback model in batches."""
#     all_embeddings: list[list[float]] = []
#     for i in range(0, len(texts), BATCH_SIZE):
#         batch = texts[i : i + BATCH_SIZE]
#         with logfire.span("Embed batch via fallback model", start=i, size=len(batch)):
#             all_embeddings.extend(_embed_fallback_batch(batch))
#     return all_embeddings


# # ── Unified embedding with runtime fallback ────────────────────────────────────


# def _ensure_fallback():
#     """Switch to the local fallback model if not already active."""
#     global _active_model, _model_type
#     if _model_type != "fallback":
#         logfire.warning("Switching to local fallback embeddings.")
#         _active_model = _load_fallback()
#         _model_type = "fallback"


# def _embed(texts: list[str], task: str) -> list[list[float]]:
#     """Embed texts using the active provider, falling back to local on failure."""
#     _init()

#     if _model_type == "jina":
#         try:
#             return _embed_jina(texts, task)
#         except Exception as e:
#             logfire.error(f"Jina Embeddings API failed: {e}. Falling back to local model.")
#             _ensure_fallback()

#     return _embed_fallback(texts)


# # ── Public API (same signatures as before) ─────────────────────────────────────


# def embed_query(query: str) -> list[float]:
#     """Embed a single query."""
#     return _embed([query], task="retrieval.query")[0]


# def embed_texts(texts: list[str]) -> list[list[float]]:
#     """Embed a list of document texts."""
#     return _embed(texts, task="retrieval.passage")



# import re

# import logfire
# import requests
# from tenacity import (
#     before_sleep_log,
#     retry,
#     retry_if_exception,
#     stop_after_attempt,
#     wait_exponential,
# )

# from app.config import settings

# BATCH_SIZE = 32
# _EMBEDDING_DIM = 1024
# _JINA_EMBEDDING_URL = "https://api.jina.ai/v1/embeddings"
# _JINA_MODEL = "jina-embeddings-v3"
# _FALLBACK_MODEL = "mixedbread-ai/mxbai-embed-large-v1"

# # Hard cap per input (characters). Jina's limit is 8192 tokens; this keeps us far
# # below it even for token-heavy text. `truncate=True` is a second safety net.
# _MAX_CHARS = 24_000

# # Jina and mxbai vectors live in DIFFERENT embedding spaces. Mixing them in one
# # collection silently ruins retrieval, so runtime/init fallback is OFF by default.
# # Enable by adding EMBEDDING_ALLOW_FALLBACK = True to your settings.
# _ALLOW_FALLBACK: bool = bool(getattr(settings, "EMBEDDING_ALLOW_FALLBACK", False))

# _active_model = None
# _model_type: str | None = None  # "jina" or "fallback"

# _CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# _SURROGATES = re.compile(r"[\ud800-\udfff]")


# # ── Input sanitising ───────────────────────────────────────────────────────────


# def _clean(text: str) -> str:
#     """Remove characters that break the JSON body / API and cap the length."""
#     if not isinstance(text, str):
#         text = str(text)
#     text = _CONTROL_CHARS.sub(" ", text)
#     text = _SURROGATES.sub("", text)
#     text = text.strip()
#     if len(text) > _MAX_CHARS:
#         text = text[:_MAX_CHARS]
#     # Jina rejects empty strings; keep a placeholder so output stays aligned
#     # one-to-one with the input list.
#     return text or "."


# # ── Model initialisation ───────────────────────────────────────────────────────


# def _load_fallback():
#     """Load the local mxbai fallback model."""
#     from sentence_transformers import SentenceTransformer

#     logfire.info(f"Loading fallback embedding model ({_FALLBACK_MODEL}, {_EMBEDDING_DIM}-dim).")
#     return SentenceTransformer(_FALLBACK_MODEL)


# def _probe_jina_api() -> bool:
#     """Verify the Jina Embeddings API is reachable with the configured key."""
#     if not settings.JINA_API_KEY:
#         logfire.info("JINA_API_KEY not set.")
#         return False

#     try:
#         response = requests.post(
#             _JINA_EMBEDDING_URL,
#             headers=_headers(),
#             json={
#                 "model": _JINA_MODEL,
#                 "task": "retrieval.query",
#                 "normalized": True,
#                 "input": ["probe"],
#             },
#             timeout=30,
#         )
#         response.raise_for_status()
#         if not response.json().get("data"):
#             raise RuntimeError("Jina API returned empty data")
#         logfire.info("Jina Embeddings API ready (jina-embeddings-v3, 1024-dim).")
#         return True
#     except Exception as e:
#         logfire.warning(f"Jina Embeddings API probe failed: {e}")
#         return False


# def _init():
#     """Initialise embedding provider once per process. Called lazily on first use."""
#     global _active_model, _model_type
#     if _model_type is not None:
#         return

#     if _probe_jina_api():
#         _active_model = None  # Jina API is stateless; no local model to keep
#         _model_type = "jina"
#     elif _ALLOW_FALLBACK:
#         logfire.warning("Using local fallback embeddings.")
#         _active_model = _load_fallback()
#         _model_type = "fallback"
#     else:
#         raise RuntimeError(
#             "Jina Embeddings API is unavailable and fallback is disabled "
#             "(set EMBEDDING_ALLOW_FALLBACK=True in settings to allow the local model)."
#         )


# # ── Public helpers ─────────────────────────────────────────────────────────────


# def get_embedding_dim() -> int:
#     """Return the vector dimension for the active model."""
#     _init()
#     return _EMBEDDING_DIM


# def get_active_model_name() -> str:
#     """Name of the model currently producing embeddings (useful for payload metadata)."""
#     _init()
#     return _JINA_MODEL if _model_type == "jina" else _FALLBACK_MODEL


# # ── Jina API embedding ─────────────────────────────────────────────────────────


# def _headers() -> dict:
#     return {
#         "Authorization": f"Bearer {settings.JINA_API_KEY}",
#         "Content-Type": "application/json",
#     }


# def _is_retryable(exc: BaseException) -> bool:
#     """Retry only network errors, 429 and 5xx. A 400 can never succeed on retry."""
#     if isinstance(exc, requests.HTTPError) and exc.response is not None:
#         code = exc.response.status_code
#         return code == 429 or code >= 500
#     return isinstance(exc, (requests.ConnectionError, requests.Timeout))


# @retry(
#     stop=stop_after_attempt(3),
#     wait=wait_exponential(multiplier=1, min=1, max=5),
#     retry=retry_if_exception(_is_retryable),
#     reraise=True,
#     before_sleep=before_sleep_log(logfire, "warning"),
# )
# def _post_jina(texts: list[str], task: str) -> list[list[float]]:
#     """Single API call. Texts must already be cleaned."""
#     response = requests.post(
#         _JINA_EMBEDDING_URL,
#         headers=_headers(),
#         json={
#             "model": _JINA_MODEL,
#             "task": task,
#             "dimensions": _EMBEDDING_DIM,
#             "normalized": True,
#             "truncate": True,  # truncate over-long inputs instead of returning 400
#             "input": texts,
#         },
#         timeout=60,
#     )

#     if not response.ok:
#         # Surface Jina's real error message instead of the generic HTTPError text.
#         logfire.error(
#             f"Jina API {response.status_code}: {response.text[:500]} "
#             f"(batch size={len(texts)}, longest input={max(len(t) for t in texts)} chars)"
#         )
#         response.raise_for_status()

#     data = sorted(response.json().get("data", []), key=lambda x: x.get("index", 0))
#     if len(data) != len(texts):
#         raise RuntimeError(f"Jina returned {len(data)} embeddings for {len(texts)} inputs")
#     return [item["embedding"] for item in data]


# def _embed_jina_batch(texts: list[str], task: str) -> list[list[float]]:
#     """
#     Embed one batch. If the API answers 400, bisect the batch to isolate the
#     offending input, log it, and raise so the problem is visible.
#     """
#     try:
#         return _post_jina(texts, task)
#     except requests.HTTPError as e:
#         status = e.response.status_code if e.response is not None else None
#         if status != 400:
#             raise

#         if len(texts) == 1:
#             logfire.error(
#                 "Jina rejected this single input (400). "
#                 f"len={len(texts[0])} preview={texts[0][:200]!r}"
#             )
#             raise

#         mid = len(texts) // 2
#         logfire.warning(f"400 on batch of {len(texts)}; bisecting to find the bad input.")
#         return _embed_jina_batch(texts[:mid], task) + _embed_jina_batch(texts[mid:], task)


# def _embed_jina(texts: list[str], task: str) -> list[list[float]]:
#     """Embed texts via the Jina API in batches."""
#     cleaned = [_clean(t) for t in texts]
#     all_embeddings: list[list[float]] = []
#     for i in range(0, len(cleaned), BATCH_SIZE):
#         batch = cleaned[i : i + BATCH_SIZE]
#         with logfire.span("Embed batch via Jina API", start=i, size=len(batch)):
#             all_embeddings.extend(_embed_jina_batch(batch, task))
#     return all_embeddings


# # ── Fallback embedding ─────────────────────────────────────────────────────────


# def _embed_fallback_batch(texts: list[str]) -> list[list[float]]:
#     """Embed texts using the local mxbai model."""
#     embeddings = _active_model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
#     return embeddings.tolist()


# def _embed_fallback(texts: list[str]) -> list[list[float]]:
#     """Embed texts via the local fallback model in batches."""
#     cleaned = [_clean(t) for t in texts]
#     all_embeddings: list[list[float]] = []
#     for i in range(0, len(cleaned), BATCH_SIZE):
#         batch = cleaned[i : i + BATCH_SIZE]
#         with logfire.span("Embed batch via fallback model", start=i, size=len(batch)):
#             all_embeddings.extend(_embed_fallback_batch(batch))
#     return all_embeddings


# # ── Unified embedding ──────────────────────────────────────────────────────────


# def _ensure_fallback():
#     """Switch to the local fallback model if not already active."""
#     global _active_model, _model_type
#     if _model_type != "fallback":
#         logfire.warning("Switching to local fallback embeddings.")
#         _active_model = _load_fallback()
#         _model_type = "fallback"


# def _embed(texts: list[str], task: str) -> list[list[float]]:
#     """Embed texts with the active provider. Falls back only if explicitly allowed."""
#     if not texts:
#         return []

#     _init()

#     if _model_type == "jina":
#         try:
#             return _embed_jina(texts, task)
#         except Exception as e:
#             if not _ALLOW_FALLBACK:
#                 logfire.error(f"Jina Embeddings API failed: {e}. Fallback disabled — raising.")
#                 raise
#             logfire.error(f"Jina Embeddings API failed: {e}. Falling back to local model.")
#             _ensure_fallback()

#     return _embed_fallback(texts)


# # ── Public API (same signatures as before) ─────────────────────────────────────


# def embed_query(query: str) -> list[float]:
#     """Embed a single query."""
#     return _embed([query], task="retrieval.query")[0]


# def embed_texts(texts: list[str]) -> list[list[float]]:
#     """Embed a list of document texts."""
#     return _embed(texts, task="retrieval.passage")




"""
Embedding service: Jina Embeddings API (jina-embeddings-v3, 1024-dim).

Design goals
- Never hang: every network call has a connect + read timeout, retries are bounded.
- Never send bad input: text is sanitised, capped and never empty.
- Never mix embedding spaces silently: local fallback is OFF unless explicitly enabled
  (EMBEDDING_ALLOW_FALLBACK = True in settings).
- Visible: batch progress is logged and Jina's real error message is surfaced.

Public API (unchanged): embed_query, embed_texts, get_embedding_dim
Extra helper: get_active_model_name
"""

import re

import logfire
import requests
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings

# ── Configuration ──────────────────────────────────────────────────────────────

_EMBEDDING_DIM = 1024
_JINA_EMBEDDING_URL = "https://api.jina.ai/v1/embeddings"
_JINA_MODEL = "jina-embeddings-v3"
_FALLBACK_MODEL = "mixedbread-ai/mxbai-embed-large-v1"

BATCH_SIZE = 32                 # max inputs per request
MAX_BATCH_CHARS = 100_000       # max total characters per request
_MAX_CHARS = 24_000             # max characters per single input
_TIMEOUT = (10, 45)             # (connect, read) seconds

# Jina and mxbai vectors live in different embedding spaces; mixing them in one
# collection ruins retrieval. Keep this False unless you accept that trade-off.
_ALLOW_FALLBACK: bool = bool(getattr(settings, "EMBEDDING_ALLOW_FALLBACK", False))

_active_model = None
_model_type: str | None = None  # "jina" or "fallback"
_session = requests.Session()

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SURROGATES = re.compile(r"[\ud800-\udfff]")


# ── Input sanitising ───────────────────────────────────────────────────────────


def _clean(text: str) -> str:
    """Strip characters that break the JSON body and cap the length. Never empty."""
    if not isinstance(text, str):
        text = str(text)
    text = _CONTROL_CHARS.sub(" ", text)
    text = _SURROGATES.sub("", text).strip()
    if len(text) > _MAX_CHARS:
        text = text[:_MAX_CHARS]
    return text or "."  # Jina rejects empty strings; keeps output aligned with input


def _make_batches(texts: list[str]):
    """Yield (start_index, batch) respecting both the item and character budgets."""
    batch: list[str] = []
    chars = 0
    start = 0
    for i, t in enumerate(texts):
        if batch and (len(batch) >= BATCH_SIZE or chars + len(t) > MAX_BATCH_CHARS):
            yield start, batch
            batch, chars, start = [], 0, i
        batch.append(t)
        chars += len(t)
    if batch:
        yield start, batch


# ── Provider initialisation ────────────────────────────────────────────────────


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.JINA_API_KEY}",
        "Content-Type": "application/json",
    }


def _load_fallback():
    from sentence_transformers import SentenceTransformer

    logfire.info(f"Loading fallback embedding model ({_FALLBACK_MODEL}).")
    return SentenceTransformer(_FALLBACK_MODEL)


def _probe_jina_api() -> bool:
    """Check the Jina API is reachable with the configured key."""
    if not settings.JINA_API_KEY:
        logfire.warning("JINA_API_KEY is not set.")
        return False
    try:
        r = _session.post(
            _JINA_EMBEDDING_URL,
            headers=_headers(),
            json={
                "model": _JINA_MODEL,
                "task": "retrieval.query",
                "normalized": True,
                "input": ["probe"],
            },
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        if not r.json().get("data"):
            raise RuntimeError("Jina API returned empty data")
        logfire.info("Jina Embeddings API ready (jina-embeddings-v3, 1024-dim).")
        return True
    except Exception as e:
        logfire.warning(f"Jina Embeddings API probe failed: {e}")
        return False


def _init():
    """Initialise the provider once per process (lazy)."""
    global _active_model, _model_type
    if _model_type is not None:
        return

    if _probe_jina_api():
        _model_type = "jina"
    elif _ALLOW_FALLBACK:
        logfire.warning("Using local fallback embeddings.")
        _active_model = _load_fallback()
        _model_type = "fallback"
    else:
        raise RuntimeError(
            "Jina Embeddings API is unavailable and fallback is disabled. "
            "Check JINA_API_KEY / network, or set EMBEDDING_ALLOW_FALLBACK = True."
        )


# ── Public helpers ─────────────────────────────────────────────────────────────


def get_embedding_dim() -> int:
    _init()
    return _EMBEDDING_DIM


def get_active_model_name() -> str:
    _init()
    return _JINA_MODEL if _model_type == "jina" else _FALLBACK_MODEL


# ── Jina embedding ─────────────────────────────────────────────────────────────


def _is_retryable(exc: BaseException) -> bool:
    """Retry network errors, 429 and 5xx only. A 400/401/404 never succeeds on retry."""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        return code == 429 or code >= 500
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


@retry(
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
    before_sleep=before_sleep_log(logfire, "warning"),
)
def _post_jina(texts: list[str], task: str) -> list[list[float]]:
    r = _session.post(
        _JINA_EMBEDDING_URL,
        headers=_headers(),
        json={
            "model": _JINA_MODEL,
            "task": task,
            "dimensions": _EMBEDDING_DIM,
            "normalized": True,
            "truncate": True,
            "input": texts,
        },
        timeout=_TIMEOUT,
    )
    if not r.ok:
        logfire.error(
            f"Jina API {r.status_code}: {r.text[:500]} "
            f"(batch={len(texts)}, longest={max(len(t) for t in texts)} chars)"
        )
        r.raise_for_status()

    data = sorted(r.json().get("data", []), key=lambda x: x.get("index", 0))
    if len(data) != len(texts):
        raise RuntimeError(f"Jina returned {len(data)} embeddings for {len(texts)} inputs")
    return [d["embedding"] for d in data]


def _embed_jina_batch(texts: list[str], task: str) -> list[list[float]]:
    """On a 400, bisect the batch to isolate (and log) the offending input."""
    try:
        return _post_jina(texts, task)
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else None
        if status != 400:
            raise
        if len(texts) == 1:
            logfire.error(
                f"Jina rejected a single input (400). len={len(texts[0])} "
                f"preview={texts[0][:200]!r}"
            )
            raise
        mid = len(texts) // 2
        logfire.warning(f"400 on batch of {len(texts)}; bisecting to find the bad input.")
        return _embed_jina_batch(texts[:mid], task) + _embed_jina_batch(texts[mid:], task)


def _embed_jina(texts: list[str], task: str) -> list[list[float]]:
    cleaned = [_clean(t) for t in texts]
    out: list[list[float]] = []
    total = len(cleaned)
    for start, batch in _make_batches(cleaned):
        out.extend(_embed_jina_batch(batch, task))
        logfire.info(f"Embedded {len(out)}/{total} chunks")
    return out


# ── Fallback embedding ─────────────────────────────────────────────────────────


def _embed_fallback(texts: list[str]) -> list[list[float]]:
    cleaned = [_clean(t) for t in texts]
    out: list[list[float]] = []
    for start, batch in _make_batches(cleaned):
        vecs = _active_model.encode(batch, show_progress_bar=False, normalize_embeddings=True)
        out.extend(vecs.tolist())
        logfire.info(f"Embedded {len(out)}/{len(cleaned)} chunks (fallback)")
    return out


# ── Unified entry point ────────────────────────────────────────────────────────


def _embed(texts: list[str], task: str) -> list[list[float]]:
    global _active_model, _model_type
    if not texts:
        return []

    _init()

    if _model_type == "jina":
        try:
            return _embed_jina(texts, task)
        except Exception as e:
            if not _ALLOW_FALLBACK:
                logfire.error(f"Jina Embeddings API failed: {e}. Fallback disabled — raising.")
                raise
            logfire.error(f"Jina Embeddings API failed: {e}. Switching to local fallback.")
            _active_model = _load_fallback()
            _model_type = "fallback"

    return _embed_fallback(texts)


def embed_query(query: str) -> list[float]:
    """Embed a single query."""
    return _embed([query], task="retrieval.query")[0]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a list of document passages."""
    return _embed(texts, task="retrieval.passage")
