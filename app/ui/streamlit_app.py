import uuid

import streamlit as st

from app.core import configure_logging, get_settings
from app.ui.api_client import CompassClient, CompassError

configure_logging(get_settings().log_level)

st.set_page_config(page_title="Compass", layout="wide")


@st.cache_resource
def _get_client() -> CompassClient:
    return CompassClient()


def _render_citations(citations: list[dict]) -> None:
    if not citations:
        return
    with st.expander(f"Sources ({len(citations)})"):
        for c in citations:
            label = f"**{c.get('doc_title', '')}**"
            section = c.get("section_number")
            if section:
                label += f" §{section}"
            header = c.get("header_path")
            if header:
                label += f" — {header}"
            st.markdown(f"- {label}")
            source = c.get("source")
            if source:
                st.caption(source)


def _render_error(exc: Exception, base_url: str) -> None:
    if isinstance(exc, CompassError):
        st.error(exc.message)
        if exc.request_id:
            st.caption(f"request_id: {exc.request_id}")
    else:
        st.error(f"API unreachable at {base_url}")


def _readiness_badge(client: CompassClient) -> tuple[str, str]:
    try:
        info = client.ready()
    except Exception:
        return ("🔴", f"Unreachable at {client.base_url}")
    if info.get("status") == "ok":
        return ("🟢", "Healthy")
    return (
        "🟠",
        f"Degraded (weaviate={info.get('weaviate', '?')}, redis={info.get('redis', '?')})",
    )


if "session_id" not in st.session_state:
    st.session_state.session_id = uuid.uuid4().hex
if "messages" not in st.session_state:
    st.session_state.messages = []

client = _get_client()

with st.sidebar:
    icon, label = _readiness_badge(client)
    st.markdown(f"### {icon} API: {label}")
    st.caption(client.base_url)

    st.divider()

    st.markdown("### Session")
    st.code(st.session_state.session_id, language=None)
    if st.button("New session", use_container_width=True):
        st.session_state.session_id = uuid.uuid4().hex
        st.session_state.messages = []
        st.rerun()

    st.divider()

    st.markdown("### Documents")
    uploaded = st.file_uploader(
        "Add markdown files",
        type=["md"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )
    if uploaded and st.button(
        f"Index {len(uploaded)} file(s)", use_container_width=True, type="primary"
    ):
        with st.spinner("Indexing..."):
            try:
                files = [(f.name, f.getvalue()) for f in uploaded]
                result = client.upload(files)
            except Exception as exc:
                _render_error(exc, client.base_url)
            else:
                st.success(
                    f"Indexed {result['chunks_indexed']} chunks across "
                    f"{len(result['files'])} file(s)"
                )

st.title("Compass")
st.caption("Conversational HR policy navigator")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            _render_citations(msg.get("citations", []))

if user_input := st.chat_input("Ask about HR policies..."):
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"), st.spinner("Thinking..."):
        try:
            response = client.chat(st.session_state.session_id, user_input)
        except Exception as exc:
            _render_error(exc, client.base_url)
        else:
            answer = response.get("answer", "")
            citations = response.get("citations", []) or []
            st.markdown(answer)
            _render_citations(citations)
            st.session_state.messages.append(
                {"role": "assistant", "content": answer, "citations": citations}
            )
