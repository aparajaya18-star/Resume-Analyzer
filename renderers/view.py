import logging

import streamlit as st
from streamlit.components.v1 import html as preview

from renderers.layout import STYLES, layout
from renderers.pdf import pdf_bytes, template


def export_word(model):
    from renderers.word import docx_bytes
    return docx_bytes(**model)


def feedback(info, model):
    pending = list(info["changes"])
    blocks = [("Header", []), *model["sections"]]
    for title, lines in blocks:
        matching = [c for c in pending if c["section"].strip().casefold() == title.strip().casefold()]
        pending = [c for c in pending if c not in matching]
        with st.expander(f"{title} · {len(matching)} changes", expanded=bool(matching)):
            left, right = st.columns(2)
            with left:
                st.caption("Rewritten section")
                if not lines:
                    st.text(model["header"]["name"])
                    if model["header"].get("headline"):
                        st.text(model["header"]["headline"])
                    lines = model["contacts"]
                for line in lines:
                    prefix = "• " if line.kind == "bullet" else ""
                    st.text(prefix + line.text + (" | " + line.extra if line.extra else ""))
            with right:
                st.caption("Feedback")
                if not matching:
                    st.write("No changes reported.")
                for change in matching:
                    show_change(change)
    if pending:
        with st.expander("Other feedback", expanded=True):
            for change in pending:
                st.text(change["section"])
                show_change(change)


def show_change(change):
    st.caption(change["change_type"] + " · " + change["severity"])
    st.text("Before — " + change["original"])
    st.text("After — " + change["improved"])
    st.text(change["reason"])


def show_resume(info):
    choice = st.selectbox("Resume template", list(STYLES))
    style = STYLES[choice]
    st.caption(style.reference)
    model = layout(info["rewritten_resume"], style)
    html = template.render(**model)
    file_name = choice.lower().replace(" ", "_")
    pdf, word = st.columns(2)
    for area, label, mime, generate in (
        (pdf, "PDF", "application/pdf", lambda: pdf_bytes(html)),
        (word, "DOCX", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         lambda: export_word(model)),
    ):
        try:
            area.download_button(f"Download {label}", generate(), f"resume_{file_name}.{label.lower()}",
                                 mime=mime, on_click="ignore", width="stretch")
        except Exception as exc:
            logging.warning("%s export failed (%s)", label, type(exc).__name__)
            area.warning(f"{label} export is unavailable. Please try again later.")

    paper, review, notes = st.tabs(["Preview", "Sections & feedback", "Overview & tips"])
    with paper:
        preview(html, height=820, scrolling=True)
    with review:
        feedback(info, model)
    with notes:
        overview = info["overview"]
        st.subheader(overview["resume_quality"])
        st.text(overview["summary"])
        for item in overview["major_changes"]:
            st.text("• " + item)
        for tip in info["additional_tips"]:
            st.text(tip["priority"] + " — " + tip["tip"])
