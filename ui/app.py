import uuid

import requests
import streamlit as st


st.set_page_config(page_title="Enterprise RAG Assistant", page_icon="💬")
st.title("Enterprise RAG Assistant")


if "memory_id" not in st.session_state:
    st.session_state.memory_id = str(uuid.uuid4())

if "histories" not in st.session_state:
    st.session_state.histories = {}


def start_fresh_conversation():
    old_id = st.session_state.get("memory_id")
    if old_id:
        st.session_state.histories.pop(old_id, None)

    # A new ID makes the agent use a separate LangGraph thread.
    st.session_state.memory_id = str(uuid.uuid4())


with st.sidebar:
    st.header("Conversation")

    api_base = st.text_input(
        "API URL",
        value="http://127.0.0.1:8000",
    ).strip().replace("\\", "/").rstrip("/")

    # Accept either the server base URL or a URL ending in /query.
    if api_base.endswith("/query"):
        api_base = api_base[:-len("/query")]

    memory_id = st.text_input("Memory ID", key="memory_id")
    st.caption("Reuse this ID to continue the same agent conversation.")

    st.button(
        "Clear chat and start fresh",
        on_click=start_fresh_conversation,
        use_container_width=True,
    )

messages = st.session_state.histories.setdefault(memory_id, [])

for message in messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


question = st.chat_input("Ask a question")

if question:
    messages.append({"role": "user", "content": question})

    with st.chat_message("user"):
        st.markdown(question)

    try:
        response = requests.post(
            f"{api_base}/query",
            json={"q": question, "thread_id": memory_id},
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()

        answer = data.get("answer") or "The API returned no answer."
        messages.append({"role": "assistant", "content": answer})

        with st.chat_message("assistant"):
            st.markdown(answer)

            sources = data.get("sources") or []
            if sources:
                with st.expander("Retrieved sources"):
                    for source in sources:
                        st.write(source)

    except requests.RequestException as exc:
        error_message = f"Could not reach the RAG API: {exc}"
        messages.append({"role": "assistant", "content": error_message})

        with st.chat_message("assistant"):
            st.error(error_message)