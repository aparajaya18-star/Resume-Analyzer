import streamlit as st
import logging

from utils.pdf import load_pdf
from utils.timer import timed_step
from renderers.view import show_resume

from orchestrator import AnalysisError, run_pipeline
from agents.project_recommendation import project_recommendation_agent
from agents.resume_rewrite import rewrite_agent


def clear_analysis():
    for key in ("context", "last_tool", "analysis_error", "compare_original", "original_pdf"):
        st.session_state.pop(key, None)


# ----- Sreamlit app -----

# Configure Streamlit app
st.set_page_config(page_title="Resume Reviewer", page_icon=":material/description:", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Archivo+Black&family=Space+Grotesk:wght@400;500;700&family=Space+Mono:wght@400;700&display=swap');
:root{--ink:#111;--cream:#F4F1EA;--lime:#C3F04F;--pink:#FF7F9F;--purple:#7B4DFF;}
footer,[data-testid="stDecoration"]{display:none;}
.stApp{background-color:var(--cream);background-size:32px 32px;
  background-image:linear-gradient(#0000000f 1px,transparent 1px),linear-gradient(90deg,#0000000f 1px,transparent 1px);}
html,body,.stApp,p,li,label,input,textarea,button{font-family:'Space Grotesk',sans-serif;}
h1,h2,h3,h4{font-family:'Archivo Black',sans-serif!important;color:var(--ink);letter-spacing:-.01em;}
[data-testid="stCaptionContainer"] p,[data-testid="stMetricLabel"] p{font-family:'Space Mono',monospace!important;}

/* cards, expanders, metrics, alerts */
div[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stMetric"],[data-testid="stAlert"]{
  border:2px solid var(--ink)!important;border-radius:6px!important;box-shadow:4px 4px 0 var(--ink);}
div[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stMetric"]{background:#fff;}
[data-testid="stExpander"]{border:2px solid var(--ink)!important;border-radius:6px!important;background:#fff;
  box-shadow:4px 4px 0 var(--ink);overflow:hidden;}
[data-testid="stExpander"] summary{background:var(--lime);font-weight:700;border-bottom:2px solid var(--ink);}
[data-testid="stExpander"] [data-testid="stExpander"] summary{background:var(--pink);}
[data-testid="stFileUploaderDropzone"]{border:2px dashed var(--ink);background:var(--cream);border-radius:6px;}

/* buttons */
.stButton button,.stDownloadButton button,.stLinkButton a{background:var(--lime);color:var(--ink);
  border:2px solid var(--ink);border-radius:6px;box-shadow:3px 3px 0 var(--ink);font-weight:700;
  transition:transform .08s,box-shadow .08s;}
.stButton button:hover,.stDownloadButton button:hover,.stLinkButton a:hover{background:var(--lime);color:var(--ink);
  border-color:var(--ink);transform:translate(-2px,-2px);box-shadow:5px 5px 0 var(--ink);}
.stButton button:active,.stDownloadButton button:active{transform:translate(3px,3px);box-shadow:0 0 0 var(--ink);}
.stButton button[kind="primary"]{background:var(--purple);}
.stButton button[kind="primary"] p{color:#fff;}

/* "Additional Tools" toolbox */
.st-key-toolbox,div[data-testid="stVerticalBlockBorderWrapper"]:has(.st-key-toolbox){background:var(--purple)!important;}
.st-key-toolbox h3{color:#fff!important;}

/* hero */
.hero{position:relative;text-align:center;padding:.5rem 0 1rem;}
.hero .tag{display:inline-block;background:var(--purple);color:#fff;font:700 .75rem 'Space Mono',monospace;
  letter-spacing:.08em;padding:.25rem .7rem;}
.hero h1{font-size:clamp(2.2rem,5vw,3.6rem);margin:.5rem 0;padding:0;}
.hero .hl{display:inline-block;background:var(--lime);border:2px solid var(--ink);box-shadow:4px 4px 0 var(--ink);
  padding:0 .3em;transform:rotate(-1.5deg);}
.hero p{margin:.2rem 0 .8rem;}
.hero .chip{display:inline-block;background:#fff;border:2px solid var(--ink);box-shadow:2px 2px 0 var(--ink);
  font:700 .75rem 'Space Mono',monospace;padding:.15rem .6rem;margin:0 .25rem .4rem;}
.burst{position:absolute;top:0;right:6%;width:64px;height:64px;filter:drop-shadow(3px 3px 0 var(--ink));
  animation:spin 14s linear infinite;}
.burst::before{content:"";display:block;height:100%;background:var(--pink);
  clip-path:polygon(50% 0,64.5% 14.9%,85.4% 14.6%,85.1% 35.5%,100% 50%,85.1% 64.5%,85.4% 85.4%,64.5% 85.1%,50% 100%,35.5% 85.1%,14.6% 85.4%,14.9% 64.5%,0 50%,14.9% 35.5%,14.6% 14.6%,35.5% 14.9%);}
@keyframes spin{to{transform:rotate(360deg);}}
@media(max-width:700px){.burst{display:none;}}
</style>
""", unsafe_allow_html=True)

left, center, right = st.columns([1,16,1])

with center:
    st.markdown("""
<div class="hero"><span class="burst"></span>
<span class="tag">AI-POWERED REVIEW</span>
<h1>Resume <span class="hl">Reviewer</span></h1>
<p>Upload a PDF and get a PDF readability estimate, skill gaps, project ideas and a full rewrite.</p>
<span class="chip">ATS readability</span><span class="chip">Skill gaps</span><span class="chip">Project ideas</span><span class="chip">Rewrite</span>
</div>""", unsafe_allow_html=True)
    with st.container(border=True):

        st.subheader(":material/upload_file: Upload Resume")
        st.caption(
            "Upload a PDF resume to receive AI-powered feedback."
        )

        st.write("")

        uploaded_file = st.file_uploader(
            "Resume PDF",
            type="pdf",
            on_change=clear_analysis,
            label_visibility="collapsed"
        )

        submit_button = st.button(":material/document_scanner: Analyze Resume", 
            type="primary",
            use_container_width=True
        )

if uploaded_file and st.session_state.get("analysis_error") and not submit_button:
    submit_button = st.button("Retry analysis")
    if not submit_button:
        st.error(st.session_state.analysis_error)

if uploaded_file and submit_button:
    clear_analysis()
    uploaded_file.seek(0)
    # Add pipeline status
    status = st.status(label="Starting Analysis...")
    def update_progress(message, state="running"):
        status.update(label=message, state=state)

    diagnostics = {}
    try:
        text, num_pages = timed_step("Load PDF", load_pdf, uploaded_file, diagnostics=diagnostics)
    except Exception:
        update_progress("Analysis failed", "error")
        st.error("Unable to read the uploaded PDF.")
        st.stop()

    if not text.strip():
        update_progress("Analysis failed", "error")
        st.error("No text could be extracted. Export a text-based PDF or run OCR on scanned pages, then upload again.")
        st.stop()

    # Save File Metadata
    file_metadata = {
        "name": uploaded_file.name,
        "type": uploaded_file.type,
        "size": uploaded_file.size,
        "total pages": num_pages,
        **diagnostics,
    }

    # Call orchestrator
    try:
        st.session_state.context = timed_step("Complete Pipeline", run_pipeline,text, file_metadata, progress=update_progress)
    except Exception as exc:
        update_progress("Analysis failed", "error")
        stage = str(exc) if isinstance(exc, AnalysisError) else "Resume analysis"
        st.session_state.analysis_error = f"{stage} failed. Please retry the analysis."
        st.rerun()

    # Keep the PDF out of the agent context and independent of uploader reruns.
    st.session_state.original_pdf = uploaded_file.getvalue()
    if st.session_state.context["errors"]:
        update_progress("Analysis finished with missing sections", "complete")
    else:
        update_progress("Analysis complete", "complete")


if "context" in st.session_state:
    context = st.session_state.context
    tools_ready = all(context.get(key) for key in ("parsed", "analysis", "skills", "ats"))
    for message in context.get("errors", {}).values():
        st.warning(message)
    with st.container(border=True, key="toolbox"):
        st.markdown("""
        <h3 style="
        text-align:center;
        color:#8fb4ff;
        margin-bottom:0.5rem;">
        Additional Tools
        </h3>
        """, unsafe_allow_html=True)

        if not tools_ready:
            st.caption("Project recommendations and resume rewriting require all four analyses. "
                       "Select Analyze Resume to try again.")
        col1, col2 = st.columns(2)
        with col1:
            project_button = st.button(":material/rocket_launch: Recommend Portfolio Projects", disabled=not tools_ready, use_container_width=True)
        with col2:
            rewrite_button = st.button(":material/auto_fix_high: Rewrite Resume", disabled=not tools_ready, use_container_width=True)

        if project_button: st.session_state.last_tool = "projects"
        if rewrite_button: st.session_state.last_tool = "rewrite"
        _a, _b = st.container(), st.container()   # result slots under the buttons; newest tool goes on top
        proj_area, rewrite_area = (_b, _a) if st.session_state.get("last_tool") == "rewrite" else (_a, _b)
    with st.expander(expanded=True, label=":material/analytics: Resume Analysis"):
        # ---- Overall Resume Score -----
        with st.container(border=True):
            st.header("Overall Resume Score")  

            scores = [
                ("ATS", context["ats"].get("ats_score")),
                ("Experience", context["analysis"]["experience_level"]),
                ("Skills", context["skills"].get("skill_score")),
            ]
            available = [(name, score) for name, score in scores if score is not None]
            for column, (name, score) in zip(st.columns(len(available)), available):
                color = "green" if score >= 5 else "red"
                column.metric(name, f":{color}[{score} / 10]", border=True,
                              help="Local PDF readability only. See ATS Analysis for evidence." if name == "ATS" else None)

        # ---- Resume Analysis -----
        with st.expander("Overview",expanded=True):
            st.subheader("Summary")
            st.write(context["analysis"].get("summary", ""))

            col1, col2 = st.columns(2)
            with col1:
                st.success("Strengths")
                for s in context["analysis"].get("strengths", []):
                    st.write(f":material/check: {s}")

            with col2:
                st.warning("Weaknesses")
                for w in context["analysis"].get("weaknesses", []):
                    st.write(f":material/warning: {w}")

            if context["analysis"].get("missing_sections"):
                st.subheader("Missing Sections:")
                for m in context["analysis"]["missing_sections"]:
                    st.write(f"• {m}")

            if context["analysis"].get("formatting_issues"):
                st.subheader("Formatting Issues:")
                for i in context["analysis"]["formatting_issues"]:
                    st.write(f"• {i}")

        # ---- Skill Gap -----
        if context["skills"]:
            with st.expander("Skills",expanded=True):
                col1, col2 = st.columns(2)
                with col1:
                    st.success("Current Skills")
                    for s in context["parsed"].get("identified_skills", []):
                        st.write(f"• {s}")

                with col2:
                    st.warning("Resume Skill Gaps")
                    st.caption("Add to Resume +")
                    for w in context["skills"].get("resume_skill_gaps", []):
                        st.write(f"• {w}")

                st.subheader("Suggested Learning")
                st.caption(":material/trending_up: How to upskill")

                recommendations = context["skills"].get("recommended_skills", [])
                for i in range(0, len(recommendations), 2):
                    col1, col2 = st.columns(2)

                    with col1.container(border=True, height=220):
                        suggestion = recommendations[i]
                        st.markdown(f"### {suggestion.get("skill", "")}")
                        st.caption(
                            f"{suggestion.get('category', "")} • {suggestion.get('priority', "")} Priority"
                        )
                        st.write(suggestion.get("reason", ""))

                    if i + 1 < len(recommendations):
                        with col2.container(border=True, height=220):
                            suggestion = recommendations[i + 1]
                            st.markdown(f"### {suggestion.get("skill", "")}")
                            st.caption(
                                f"{suggestion.get('category', "")} • {suggestion.get('priority', "")} Priority"
                            )
                            st.write(suggestion.get("reason", ""))

        # ---- ATS Score + Analysis (RAG Agent) ----
        if context["ats"]:
            with st.expander("ATS Analysis",expanded=True):
                ats = context["ats"]
                score = ats["ats_score"]
                st.metric("PDF readability estimate", "Insufficient text" if score is None else f"{score} / 10")
                st.caption("Local checks start at 10 and subtract the points shown below. "
                           "They cannot verify every field or reading order, predict hiring outcomes, "
                           "or measure job fit.")
                st.write(ats.get("analysis", ""))
                docs = {d["id"]: d for d in ats.get("retrieved_context", [])}
                for check, step in zip(ats.get("checks", []), ats.get("improvements", [])):
                    with st.container(border=True):
                        points = check["points"]
                        st.caption(f"−{points} points" if points else "For review · no deduction")
                        st.write(check["observation"])
                        st.text(step)
                        ref = docs[check["reference"]]
                        st.markdown(f'[{ref["source"]} · {ref["section"]}]({ref["url"]})')

                with st.expander("Check extracted text against your PDF"):
                    st.text(context.get("input", {}).get("resume_text", ""))
                with st.expander("Sources and parsing guidance"):
                    for doc in docs.values():
                        st.markdown(f'**[{doc["title"]}]({doc["url"]})**')
                        st.caption(f'{doc["source"]} · {doc["date"]} · {doc["format"]} · {doc["license"]}')
                        st.write(doc["section"])
                        st.text(doc["content"])

    if tools_ready and project_button:
        if not context.get("projects") or isinstance(context["projects"], dict):  # allows retry after an error
            with proj_area, st.spinner("Searching for suitable projects..."):
                try:
                    context["projects"] = timed_step("Complete Project rec",project_recommendation_agent,context)
                except Exception as exc:
                    logging.warning("Project recommendation failed (%s)", type(exc).__name__)
                    context["projects"] = {
                        "error": "Project recommendations are unavailable at the moment. Try again later."
                    }

            st.session_state.context = context

    if st.session_state.context.get("projects"):
        projects = st.session_state.context["projects"]
        with proj_area.expander(expanded=True, label=":material/lightbulb: Project Recommendations"):
            st.header("Project Recommendations")
            if isinstance(projects, dict) and "error" in projects:
                st.warning(projects["error"])
            else:
                for p in projects:
                    try:
                        with st.container(border=True):
                            st.subheader(p.get("title", ""))
                            col1, col2, col3 = st.columns(3)
                            with col1:
                                st.metric(label="Difficulty", value=p.get("difficulty", ""), border=True)
                            with col2:
                                st.metric(label="Time", value=p.get("time_estimate", ""), border=True)
                            with col3:
                                st.metric(label="Portfolio Impact", value=f"{p.get('portfolio_impact', 0)} / 10", border=True)

                            st.write(p.get("overview", ""))

                            st.caption("Why this project?")
                            st.write(p.get("why_now", ""))

                            st.caption("Skills")
                            for skill in p.get("skills", []):
                                st.write(f"• {skill}")

                            with st.expander("Resources", expanded=True):
                                for resource in p.get("resources", []):
                                    st.markdown(f"- [{resource.get('title', "")}]({resource.get('url', "")})")
                    except Exception:
                        st.warning("Couldn't display one recommendation.")

    # ---- Resume rewrite Agent ----
    if tools_ready and rewrite_button:
        if not context.get("rewrite") or "error" in context["rewrite"]:  # allows retry after an error
            with rewrite_area, st.spinner("Rewriting Resume..."):
                try:
                    context["rewrite"] = rewrite_agent(context)
                except Exception as exc:
                    logging.warning("Resume rewrite failed (%s)", type(exc).__name__)
                    context["rewrite"] = {
                        "error": "Resume rewrite is unavailable at the moment. Try again later."
                    }

            st.session_state.context = context

    if st.session_state.context.get("rewrite"):
        resume_info = st.session_state.context["rewrite"]
        if isinstance(resume_info, dict) and "error" in resume_info:
            rewrite_area.warning(resume_info["error"])
            st.stop()
        else:
            resume = resume_info.get("rewritten_resume")
            if not resume:
                rewrite_area.error("Resume rewrite could not be generated.")
                st.stop()

        with rewrite_area.expander(expanded=True, label=":material/edit_note: Resume Rewrite"):
            st.header("Rewritten Resume")

            try:
                show_resume(resume_info, st.session_state.get("original_pdf"))
            except Exception as exc:
                logging.warning("Resume preview failed (%s)", type(exc).__name__)
                st.warning("Unable to display this rewrite. Please regenerate it.")
                if st.button("Clear rewrite and enable retry"):
                    context["rewrite"] = {}
                    st.rerun()
