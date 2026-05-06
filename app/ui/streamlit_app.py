import uuid

import streamlit as st

from app.core import configure_logging, get_settings
from app.ui.api_client import CompassClient

configure_logging(get_settings().log_level)

st.set_page_config(page_title="Compass", layout="wide")


@st.cache_resource
def _get_client() -> CompassClient:
    return CompassClient()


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

st.title("Compass")
st.caption("Conversational HR policy navigator")
