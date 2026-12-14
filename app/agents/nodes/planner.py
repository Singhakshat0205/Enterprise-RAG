import logfire

from app.agents.state import AgentState
from app.gateways.client import get_langchain_llm


planner_llm = get_langchain_llm("planner")


def planner_node(state: AgentState):
    """Decide whether to use conversation history or search documentation."""

    messages = state.get("messages", [])
    history = ""

    for msg in messages[:-1]:
        role = "User" if msg["role"] == "user" else "Assistant"
        history += f"{role}: {msg['content']}\n"

    user_message = messages[-1]["content"] if messages else ""

    prompt = f"""
You are an assistant planner. Analyze the conversation history and latest message.

CONVERSATION HISTORY:
{history}

LATEST MESSAGE:
"{user_message}"

If the latest message is a greeting or can be answered using conversation history
alone, output exactly: CONVERSATIONAL

If it asks for technical information that needs the knowledge base, output a
concise search query.

Output only CONVERSATIONAL or the search query.
"""

    with logfire.span("Planner Decision"):
        decision = planner_llm.invoke(prompt).content.strip()
        logfire.info(
            "Planner decision",
            decision=decision,
            user_message=user_message,
        )

    if decision.upper().rstrip(".") == "CONVERSATIONAL":
        return {
            "current_query": "CONVERSATIONAL",
            "status": "Handling conversationally (using memory)",
            "plan": ["Intent: Conversational/Memory", "Retrieval: Skipped"],
        }

    # Do not send an empty search query to Qdrant.
    if not decision:
        logfire.warning("Planner returned an empty decision; using the user message.")
        decision = user_message

    return {
        "current_query": decision,
        "status": f"Technical research needed. Searching for: {decision}",
        "plan": ["Intent: Technical", f"Search Term: {decision}"],
    }