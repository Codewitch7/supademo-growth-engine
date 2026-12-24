"""Shared Streamlit navigation for detailed analytics across modules."""
from pathlib import Path
import runpy
import streamlit as st

st.set_page_config(page_title="Growth Command Centre", layout="wide")
def market_page():
    runpy.run_path(str(Path(__file__).with_name("module_01.py")))

def content_page():
    runpy.run_path(str(Path(__file__).with_name("module_02.py")))

pages = [
    st.Page(market_page, title="Market intelligence", icon="🔎"),
    st.Page(content_page, title="Search and content", icon="📝"),
]
st.navigation(pages).run()
