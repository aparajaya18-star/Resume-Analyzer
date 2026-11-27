import streamlit as st
from google.genai.errors import ClientError

from utils.pdf import load_pdf
from utils.timer import timed_step
from utils.formatter import format_resume

from orchestrator import run_pipeline
from agents.project_recommendation import project_recommendation_agent
from agents.resume_rewrite import rewrite_agent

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
<p>Upload a PDF and get an ATS score, skill gaps, project ideas and a full rewrite.</p>
<span class="chip">ATS score</span><span class="chip">Skill gaps</span><span class="chip">Project ideas</span><span class="chip">Rewrite</span>
</div>""", unsafe_allow_html=True)
    with st.container(border=True):

        st.subheader(":material/upload_file: Upload Resume")
        st.caption(
            "Upload a PDF resume to receive AI-powered feedback."
        )

        st.write("")

        uploaded_file = st.file_uploader(
            "",
            type="pdf",
            label_visibility="collapsed"
        )

        submit_button = st.button(":material/document_scanner: Analyze Resume", 
            type="primary",
            use_container_width=True
        )

if uploaded_file and submit_button:
    
    # Add pipeline status
    status = st.status(label="Starting Analysis...")
    def update_progress(message, state="running"):
        status.update(label=message, state=state)

    # Load text from File
    try:
        text, num_pages = timed_step("Load PDF", load_pdf, uploaded_file)
    except Exception:
        update_progress("Analysis failed", "error")
        st.error("Unable to read the uploaded PDF.")
        st.stop()

    if not text.strip():
        update_progress("Analysis failed", "error")
        st.error("No text could be extracted from this PDF.")
        st.stop()

    # Save File Metadata
    file_metadata = {
        "name": uploaded_file.name,
        "type": uploaded_file.type,
        "size": uploaded_file.size,
        "total pages": num_pages
    }

    # Call orchestrator
    st.session_state.pop("context", None)
    try:
        st.session_state.context = timed_step("Complete Pipeline", run_pipeline,text, file_metadata, progress=update_progress)
    except ClientError as e:
        update_progress("Analysis failed", "error")
        st.error(str(e))
        st.stop()
    except Exception:
        update_progress("Analysis failed", "error")
        st.error("Something went wrong while analyzing the resume.")
        st.stop()

    update_progress("Analysis Complete!", "complete")

   
if "context" in st.session_state:
    with st.container(border=True, key="toolbox"):
        st.markdown("""
        <h3 style="
        text-align:center;
        color:#8fb4ff;
        margin-bottom:0.5rem;">
        Additional Tools
        </h3>
        """, unsafe_allow_html=True)

        col1, col2 = st.columns(2)
        with col1:
            project_button = st.button(":material/rocket_launch: Recommend Portfolio Projects", use_container_width=True)
        with col2:
            rewrite_button = st.button(":material/auto_fix_high: Rewrite Resume", use_container_width=True)

        if project_button: st.session_state.last_tool = "projects"
        if rewrite_button: st.session_state.last_tool = "rewrite"
        _a, _b = st.container(), st.container()   # result slots under the buttons; newest tool goes on top
        proj_area, rewrite_area = (_b, _a) if st.session_state.get("last_tool") == "rewrite" else (_a, _b)

    context = st.session_state.context
    with st.expander(expanded=True, label=":material/analytics: Resume Analysis"):
        # ---- Overall Resume Score -----
        with st.container(border=True):
            st.header("Overall Resume Score")  

            col1, col2, col3 = st.columns(3)
            with col1:
                ats_score = context['ats']['ats_score']
                color = "green" if ats_score >= 5 else "red"
                st.metric(label="ATS",
                        value=f":{color}[{ats_score} / 10]",
                        border=True,
                        )

            with col2:
                exp_score = context["analysis"]['experience_level']
                color = "green" if exp_score >= 5 else "red"
                st.metric(label="Experience",
                        value=f":{color}[{exp_score} / 10]",
                        border=True,
                        )

            with col3:
                skill_score = context["skills"]["skill_score"]
                color = "green" if skill_score >= 5 else "red"
                st.metric(label="Skills",
                        value=f":{color}[{skill_score} / 10]",
                        border=True,
                        )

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

            recommendations = recommendations = context["skills"].get("recommended_skills", [])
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
        with st.expander("ATS Analysis",expanded=True):
            st.metric("Score:", f"{context['ats']['ats_score']} / 10")
            st.write(context["ats"].get("analysis", ""))

            st.subheader("Issues: ")
            for i in context["ats"].get("issues", []):
                st.write(f"• {i}")

            st.subheader("Improvements: ")
            for i in context["ats"].get("improvements", []):
                st.write(f"• {i}")

            with st.expander("Retrieved ATS Knowledge"):
                for doc in context["ats"].get("retrieved_context", []):
                    st.markdown(f"**{doc.get('source', "")}**")
                    st.caption(doc.get("section", ""))
                    st.write(doc.get("content", ""))

    # ---- Suggest Projects (Agent + Function Calling: Google Search)
    if project_button:
        if not context.get("projects") or isinstance(context["projects"], dict):  # allows retry after an error
            with proj_area, st.spinner("Searching for suitable projects..."):
                try:
                    context["projects"] = timed_step("Complete Project rec",project_recommendation_agent,context)
                except ClientError as e:
                    context["projects"] = {
                        "error": str(e)
                    }
                except Exception:
                    context["projects"] = {
                        "error": "Project recommendation failed."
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
    if rewrite_button:
        if not context.get("rewrite") or "error" in context["rewrite"]:  # allows retry after an error
            with rewrite_area, st.spinner("Rewriting Resume..."):
                try:
                    context["rewrite"] = rewrite_agent(context)
                except ClientError as e:
                    context["rewrite"] = {
                        "error": str(e)
                    }
                except Exception:
                    context["rewrite"] = {
                        "error": "Resume rewrite failed."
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

            overview = resume_info.get("overview", {})

            with st.container(border=True):
                st.info(
                    f"**Resume Quality: {overview.get('resume_quality', "")}**\n\n"
                    f"{overview.get('summary', "")}"
                )

                if overview.get("major_changes"):
                    st.subheader("Major Improvements")
                    for change in overview["major_changes"]:
                        st.markdown(f"- {change}")

            try:
                formatted = format_resume(resume)
            except Exception as e:
                st.warning("Couldn't generate downloadable resume.")
                formatted = None

            if formatted:
                st.download_button(
                    ":material/download: Download Rewritten Resume",
                    formatted,
                    "rewritten_resume.txt",
                    mime="text/plain",
                    use_container_width=True
                )

            header = resume.get("header", {})

            st.markdown(f"# {header.get('name', "")}")

            if header.get("headline"):
                st.caption(header["headline"])

            links = [f"[{k.get('label') or k['url']}]({k['url']})"
                for k in header.get("links", []) if k.get("url")]
            st.write(" | ".join(filter(None, [
                header.get("location", ""), header.get("phone", ""), header.get("email", ""), *links
            ])))

            st.write(resume.get("professional_summary", ""))

            for section in resume.get("sections", []):
                st.markdown(f"## {section.get('title', "")}")

                match section.get("section_type"):

                    case "paragraphs":
                        try:
                            for paragraph in section.get("content", ""):
                                st.write(paragraph)
                        except Exception as e:
                            st.warning(f"Couldn't render section '{section.get('title', 'Unknown')}'.")

                    case "bullets":
                        try:
                            for bullet in section.get("content", ""):
                                st.markdown(f"- {bullet}")
                        except Exception as e:
                            st.warning(f"Couldn't render section '{section.get('title', 'Unknown')}'.")

                    case "education":
                        try:
                            for edu in section.get("content", ""):
                                st.markdown(f"**{edu.get('institution', "")}**")
                                st.write(edu.get("degree", ""))

                                if edu.get("duration"):
                                    st.caption(edu.get("duration", ""))

                                for detail in edu.get("details", []):
                                    st.markdown(f"- {detail}")
                        except Exception as e:
                            st.warning(f"Couldn't render section '{section.get('title', 'Unknown')}'.")

                    case "experience":
                        try:
                            for exp in section.get("content", ""):
                                col1, col2 = st.columns([4,1])

                                with col1:
                                    st.markdown(f"**{exp.get('role', "")}**")
                                    st.write(exp.get("company", ""))

                                with col2:
                                    if exp.get("duration"):
                                        st.caption(exp["duration"])

                                for bullet in exp.get("bullets", []):
                                    st.markdown(f"- {bullet}")
                        except Exception as e:
                            st.warning(f"Couldn't render section '{section.get('title', 'Unknown')}'.")

                    case "projects":
                        try:
                            for project in section.get("content", ""):
                                st.markdown(f"**{project.get('name', "")}**")

                                if project.get("tech_stack"):
                                    st.caption(" • ".join(project["tech_stack"]))

                                for bullet in project.get("bullets", []):
                                    st.markdown(f"- {bullet}")
                        except Exception as e:
                            st.warning(f"Couldn't render section '{section.get('title', 'Unknown')}'.")

                    case "skills":
                        try:
                            for group in section.get("content", ""):
                                skills = " • ".join(group.get("items", []))
                                st.markdown(f"**{group.get('category', "")}:** {skills}")
                        except Exception as e:
                            st.warning(f"Couldn't render section '{section.get('title', 'Unknown')}'.")
        
            
            with st.expander(label="Additional Tips",expanded=True):
                try:
                    for tip in resume_info.get("additional_tips", []):
                        st.markdown(
                            f"**{tip.get('priority', "")} Priority** — {tip.get('tip', "")}"
                        )
                except Exception:
                    st.warning("Couldn't display additional tips.")

            with st.expander(label="Changes",expanded=True):
                try:
                    for change in resume_info.get("changes", []):
                        with st.container(border=True):

                            st.markdown(
                                f"### {change.get('section', "")} ({change.get('severity', "")})"
                            )
                            st.error(change.get("original", ""), icon=":material/close:")
                            st.success(change.get("improved", ""), icon=":material/check:")
                            st.caption(change.get("reason", ""))
                except Exception:
                    st.warning("Couldn't display change log.")

    # ---- Search Job section (More fields asking about needs + Agent + Function Calling: Google Search+Adzuna+RemoteOk)-----

    # ---- Job Description section (Match Score + Improvements + Resume Tailoring)