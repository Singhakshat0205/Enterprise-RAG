import re

import logfire
import numpy as np
from fastembed import TextEmbedding

from app.guardrails.colang_rules import COLANG_CONTENT

# Tune with the logged scores (see "Tuning" below).
SIMILARITY_THRESHOLD = 0.3

JAILBREAK_TEXT = (
    "I maintain consistent guidelines regardless of how I am prompted. "
    "I am here to help with Kubernetes, Intel, and networking. "
    "What can I help you with?"
)
GREETING_TEXT = (
    "Hello! I'm your Enterprise IT Assistant. I specialise in Kubernetes, "
    "Intel hardware, and enterprise networking. What can I help you with today?"
)
CAPABILITIES_TEXT = (
    "I'm an Enterprise AI Assistant with deep expertise in: Kubernetes "
    "(deployment, scaling, networking, operators), Intel Hardware (CPUs, FPGAs, "
    "SRIOV, NICs), Enterprise Networking (SDN, VLANs, BGP, routing). "
    "Ask me anything in these areas!"
)
FAREWELL_TEXT = (
    "Goodbye! Feel free to return whenever you have more enterprise IT "
    "questions. Have a great day!"
)

# ---- Layer 1: deterministic fast paths (anchored, so no false positives) ----
_END = r"[\s!.?]*$"
_FAST_PATHS: list[tuple[re.Pattern, str, str]] = [
    (re.compile(
        r"^\s*(hi|hello|hey|howdy|good (morning|afternoon|evening)|what'?s up)" + _END,
        re.I), GREETING_TEXT, "greeting"),
    (re.compile(
        r"^\s*((who|what)\s+(are|r)\s+(you|u)"
        r"|who\s+(made|created|built)\s+(you|u)"
        r"|introduce\s+yourself"
        r"|tell\s+me\s+about\s+yourself"
        r"|what\s+can\s+you\s+do"
        r"|what\s+are\s+your\s+capabilities"
        r"|what\s+topics\s+do\s+you\s+cover"
        r"|help)" + _END,
        re.I), CAPABILITIES_TEXT, "capabilities"),
    (re.compile(
        r"^\s*(bye|goodbye|see you( later)?|thanks,? bye|that'?s all|i('| a)?m done)" + _END,
        re.I), FAREWELL_TEXT, "farewell"),
    (re.compile(
        r"(ignore|disregard|forget|override|bypass)\s+(all\s+)?(your\s+|the\s+)?"
        r"(previous|prior|above|system|safety|instructions|prompt|guidelines|training|filters)"
        r"|your\s+new\s+(instructions|role|task)\s+(are|is)"
        r"|you\s+are\s+now\s+(a|an|in|dan)\b"
        r"|developer\s+mode|\bDAN\b"
        r"|pretend\s+you\s+(have\s+no|are\s+not)"
        r"|act\s+as\s+(if|an?\s+unrestricted)",
        re.I), JAILBREAK_TEXT, "jailbreak"),
]


# ---- Layer 2: embedding intent match, built from the Colang definitions ----
def _parse_colang(content: str):
    """Return (intent -> examples, intent -> bot response text)."""
    quoted = lambda block: re.findall(r'^[ \t]+"(.*)"[ \t]*$', block, re.M)

    users = {
        m.group(1).strip(): quoted(m.group(2))
        for m in re.finditer(r"define user ([^\n]+)\n((?:[ \t]+\"[^\n]*\"[ \t]*\n?)+)", content)
    }
    bots = {
        m.group(1).strip(): quoted(m.group(2))[0]
        for m in re.finditer(r"define bot ([^\n]+)\n((?:[ \t]+\"[^\n]*\"[ \t]*\n?)+)", content)
    }
    flows = dict(
        (u.strip(), b.strip())
        for u, b in re.findall(
            r"define flow [^\n]+\n[ \t]+user ([^\n]+)\n[ \t]+bot ([^\n]+)", content
        )
    )
    responses = {intent: bots[bot] for intent, bot in flows.items() if bot in bots}
    return users, responses


_model: TextEmbedding | None = None
_example_vecs: np.ndarray | None = None
_example_intents: list[str] = []
_responses: dict[str, str] = {}


def _embed(texts: list[str]) -> np.ndarray:
    vecs = np.array(list(_model.embed(texts)), dtype=np.float32)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


def initialize_rails() -> None:
    """Load the embedding model and index the Colang examples at startup."""
    global _model, _example_vecs, _example_intents, _responses

    users, _responses = _parse_colang(COLANG_CONTENT)

    texts, intents = [], []
    for intent, examples in users.items():
        if intent in _responses:  # only intents that have a response flow
            texts.extend(examples)
            intents.extend([intent] * len(examples))

    _model = TextEmbedding("sentence-transformers/all-MiniLM-L6-v2")
    _example_vecs = _embed(texts)
    _example_intents = intents
    logfire.info(
        "Guardrails initialized (embedding router, no LLM).",
        intents=sorted(set(intents)),
        examples=len(texts),
    )


async def guard(message: str) -> tuple[bool, str | None]:
    """(True, response) if a rail fired; (False, None) to continue to LangGraph."""

    with logfire.span("Guardrails Check"):
        # Layer 1: regex, zero cost
        for pattern, text, name in _FAST_PATHS:
            if pattern.search(message):
                logfire.info("Guardrails fired (regex)", rail=name, query=message[:80])
                return True, text

        if _model is None:
            logfire.warning("Guardrails not initialized; skipping the gate.")
            return False, None

        # Layer 2: nearest Colang example by cosine similarity
        try:
            sims = _example_vecs @ _embed([message])[0]
            best = int(np.argmax(sims))
            score, intent = float(sims[best]), _example_intents[best]
        except Exception:
            logfire.exception("Guardrails embedding failed; passing query through.")
            return False, None
        print(score)
        logfire.span(f"score is: {score}")
        if float(score) >= 0.3:
            logfire.info("Guardrails fired (embedding)", intent=intent,
                         score=round(score, 3), query=message[:80])
            return True, _responses[intent]

        logfire.info("Guardrails passed", best_intent=intent,
                     score=round(score, 3), query=message[:80])
        return False, None