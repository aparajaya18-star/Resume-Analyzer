import logging
from base64 import b64encode
from html import escape

import pymupdf
import streamlit as st

from renderers.layout import STYLES, layout
from renderers.pdf import pdf_bytes, template


def export_word(model):
    from renderers.word import docx_bytes
    return docx_bytes(**model)


def toggle_original():
    st.session_state.compare_original = not st.session_state.get("compare_original", False)


@st.fragment
def compare_preview(html, original_pdf):
    original = original_pdf is not None and st.session_state.get("compare_original", False)
    label, action = st.columns([2, 1], vertical_alignment="center")
    label.caption("ORIGINAL UPLOAD" if original else "REWRITTEN RESUME")
    action.button("Back to rewrite" if original else "Compare with original",
                  icon=":material/compare_arrows:", on_click=toggle_original,
                  disabled=original_pdf is None, width="stretch")
    if original:
        try:
            with pymupdf.open(stream=original_pdf, filetype="pdf") as doc:
                with st.container(height=820):
                    for page in doc:
                        scale = min(2, 1600 / max(page.rect.width, page.rect.height))
                        image = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
                        # Embed the rasterized page so the browser needs no separate media URL.
                        data = b64encode(image.tobytes("png")).decode("ascii")
                        title = f"Page {page.number + 1} of {len(doc)}"
                        st.html(f'<img alt="{title}" style="display:block;width:100%;height:auto" '
                                f'src="data:image/png;base64,{data}">')
                        st.caption(title)
            return
        except Exception as exc:
            logging.warning("Original preview failed (%s)", type(exc).__name__)
            st.warning("Couldn’t open the original PDF. Showing the rewrite instead.")
    st.iframe(html, height=820)


def section_copy(model, lines):
    if not lines:
        header = model["header"]
        st.html(f"<strong>{escape(header['name'])}</strong><br>{escape(header.get('headline', ''))}")
        lines = model["contacts"]
    parts = []
    for line in lines:
        text, extra = escape(line.text), escape(line.extra)
        if line.kind in ("entry", "skill"):
            text = f"<strong>{text}</strong>"
        elif line.kind == "sub":
            text = f"<em>{text}</em>"
        elif line.kind == "bullet":
            text = "• " + text
        if extra:
            text += (": " if line.kind == "skill" else " · ") + extra
        parts.append(f"<p>{text}</p>")
    if parts:
        st.html('<div class="review-copy">' + "".join(parts) + "</div>")


def feedback(info, model):
    pending = list(info["changes"])
    for title, lines in [("Header", []), *model["sections"]]:
        matching = [c for c in pending if c["section"].strip().casefold() == title.strip().casefold()]
        pending = [c for c in pending if c not in matching]
        count = len(matching)
        summary = "No edits" if not count else f"{count} change" + ("s" if count > 1 else "")
        with st.expander(f"{title} · {summary}", expanded=bool(count)):
            left, right = st.columns(2, gap="medium")
            with left:
                st.markdown("**:material/article: Rewritten section**")
                section_copy(model, lines)
            with right:
                st.markdown("**:material/rate_review: Feedback**")
                if not matching:
                    st.caption("No changes reported for this section.")
                for change in matching:
                    show_change(change)
    if pending:
        with st.expander("Other feedback", expanded=True):
            for change in pending:
                st.caption(change["section"])
                show_change(change)


def show_change(change):
    with st.container(border=True):
        st.caption(f"{change['change_type']} · {change['severity']} edit")
        for label, key in (("Original", "original"), ("Rewritten", "improved")):
            if change[key]:
                st.html(f'<div class="review-diff {key}"><b>{label}</b><br>{escape(change[key])}</div>')
        st.markdown("**Why this changed**")
        st.text(change["reason"])


def overview_and_tips(info):
    overview = info["overview"]
    st.html(f'<div class="review-summary"><b>Resume quality</b> '
            f'<span>{escape(overview["resume_quality"])}</span>'
            f'<p>{escape(overview["summary"])}</p></div>')
    changes, tips = st.columns(2, gap="medium")
    with changes:
        st.markdown("#### :material/task_alt: Key improvements")
        if not overview["major_changes"]:
            st.caption("No major changes were needed.")
        for item in overview["major_changes"]:
            st.html(f'<div class="review-item"><b>✓</b> {escape(item)}</div>')
    with tips:
        st.markdown("#### :material/lightbulb: Next steps")
        if not info["additional_tips"]:
            st.caption("No additional tips for this rewrite.")
        for tip in info["additional_tips"]:
            st.html(f'<div class="review-item"><span>{escape(tip["priority"])} priority</span>'
                    f'<p>{escape(tip["tip"])}</p></div>')


def show_resume(info, original_pdf=None):
    st.html("""
    <style>
    .st-key-resume_template .react-aria-ComboBox > div {
        background:var(--pink)!important; color:var(--ink); border:2px solid var(--ink);
        box-shadow:3px 3px 0 var(--ink); border-radius:6px; font-weight:700}
    .st-key-resume_template .react-aria-ComboBox:focus-within > div {
        outline:3px solid var(--purple); outline-offset:3px}
    .review-copy p {margin:0 0 .55rem; overflow-wrap:anywhere}
    .review-summary,.review-item {border:2px solid var(--ink); border-radius:6px;
        padding:1rem; background:white; box-shadow:3px 3px 0 var(--ink); overflow-wrap:anywhere}
    .review-summary {background:var(--cream)}
    .review-summary b {font:1.15rem 'Archivo Black',sans-serif; margin-right:.5rem}
    .review-summary span,.review-item span {display:inline-block; padding:.2rem .55rem;
        border:1px solid var(--ink); background:var(--lime); font:700 .8rem 'Space Mono',monospace}
    .review-item span {background:var(--pink)}
    .review-item b {color:var(--purple); margin-right:.35rem}
    .review-summary p,.review-item p {margin:.65rem 0 0}
    .review-diff {border-left:4px solid var(--pink); padding:.6rem .85rem;
        background:#fff1f5; overflow-wrap:anywhere; white-space:pre-wrap}
    .review-diff.improved {border-color:#89b720; background:#f3fcdd}
    .review-diff b {font:700 .8rem 'Space Mono',monospace}
    </style>
    """)
    choice = st.selectbox("Resume template", list(STYLES), key="resume_template")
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
        compare_preview(html, original_pdf)
    with review:
        feedback(info, model)
    with notes:
        overview_and_tips(info)
