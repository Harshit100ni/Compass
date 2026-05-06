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


def _readiness_icon(client: CompassClient) -> str:
    try:
        info = client.ready()
    except Exception:
        return "🔴"
    if info.get("status") == "ok":
        return "🟢"
    return "🟠"


if "session_id" not in st.session_state:
    st.session_state.session_id = uuid.uuid4().hex
if "messages" not in st.session_state:
    st.session_state.messages = []
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0
if "indexing" not in st.session_state:
    st.session_state.indexing = False
if "upload_banner" not in st.session_state:
    st.session_state.upload_banner = None

client = _get_client()

with st.sidebar:
    col_status, col_action = st.columns([1, 4])
    with col_status:
        st.button(
            _readiness_icon(client),
            disabled=True,
            use_container_width=True,
            key="readiness_status",
        )
    with col_action:
        if st.button("New chat", use_container_width=True):
            st.session_state.session_id = uuid.uuid4().hex
            st.session_state.messages = []
            st.rerun()

    st.divider()

    st.markdown("### Documents")

    banner = st.session_state.upload_banner
    if banner:
        kind, message, *extra = banner
        if kind == "success":
            st.success(message)
        else:
            st.error(message)
            if extra and extra[0]:
                st.caption(f"request_id: {extra[0]}")
        st.session_state.upload_banner = None

    uploaded = st.file_uploader(
        "Add markdown files",
        type=["md"],
        accept_multiple_files=True,
        label_visibility="collapsed",
        key=f"uploader-{st.session_state.uploader_key}",
    )
    if uploaded:
        is_indexing = st.session_state.indexing
        button_label = "⏳ Indexing..." if is_indexing else f"Index {len(uploaded)} file(s)"
        if st.button(
            button_label,
            use_container_width=True,
            type="primary",
            disabled=is_indexing,
        ):
            st.session_state.indexing = True
            st.rerun()

        if is_indexing:
            try:
                files = [(f.name, f.getvalue()) for f in uploaded]
                result = client.upload(files)
            except CompassError as exc:
                st.session_state.upload_banner = ("error", exc.message, exc.request_id)
            except Exception:
                st.session_state.upload_banner = (
                    "error",
                    f"API unreachable at {client.base_url}",
                    None,
                )
            else:
                st.session_state.upload_banner = (
                    "success",
                    f"Indexed {result['chunks_indexed']} chunks across "
                    f"{len(result['files'])} file(s)",
                )
                st.session_state.uploader_key += 1
            st.session_state.indexing = False
            st.rerun()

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
