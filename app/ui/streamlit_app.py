import streamlit as st

from app.core import configure_logging, get_settings

configure_logging(get_settings().log_level)

st.set_page_config(page_title="Compass", layout="wide")
st.title("Compass")
st.caption("Conversational HR policy navigator")
