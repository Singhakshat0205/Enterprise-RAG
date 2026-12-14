import logfire

from app.agents.state import AgentState
from app.gateways.client import get_langchain_llm


llm = get_langchain_llm("responder")


def generate_node(state: AgentState):
    """Generate a response using conversation history or retrieved context."""

    query = state["current_query"]
    messages = state.get("messages", [])

    history_str = ""
    for msg in messages[:-1]:
        role = "User" if msg["role"] == "user" else "Assistant"
        history_str += f"{role}: {msg['content']}\n"

    user_msg = messages[-1]["content"] if messages else ""

    if query == "CONVERSATIONAL":
        logfire.info("Generating conversational response using memory.")

        prompt = f"""
You are a helpful Enterprise AI Assistant.
Answer the user's specific latest question using the conversation history.
Do not respond with a generic greeting unless the user greeted you.
If the history does not contain the answer, say that you cannot determine it
from the conversation so far.

CONVERSATION HISTORY:
{history_str}

LATEST USER MESSAGE:
"{user_msg}"

Answer directly.
"""
    else:
        logfire.info("Generating technical RAG response.")

        max_context_chars = 25000
        full_context = ""

        for doc in state.get("documents", []):
            if len(full_context) + len(doc) <= max_context_chars:
                full_context += doc + "\n\n"
            else:
                logfire.warning(
                    "Context truncated to fit the model context limit."
                )
                break

        prompt = f"""
You are a Senior Technical Architect.
Answer the user's question using the technical context.
If the context does not contain the answer, say so; do not invent details.

TECHNICAL CONTEXT:
{full_context}

CONVERSATION HISTORY:
{history_str}

USER QUESTION:
"{user_msg}"
"""

    with logfire.span("LLM Synthesis"):
        try:
            response = llm.invoke(prompt)
            content = response.content

            logfire.info("Response synthesized via LiteLLM.")

            return {
                "final_answer": content,
                "status": "Response generated",
                "plan": state["plan"],
                "messages": [
                    {"role": "assistant", "content": content}
                ],
            }

        except Exception as exc:
            logfire.error(f"LLM generation failed: {exc}")
            raise