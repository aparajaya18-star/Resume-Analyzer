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
st.set_page_config(
    page_title="Resume Reviewer",
    layout="wide"
)
st.markdown(
    "<div style='height:20px'></div>",
    unsafe_allow_html=True
)

left, center, right = st.columns([1,16,1])

with center:
    st.markdown("<h1 style='text-align: center;'>Resume Reviewer</h1>", unsafe_allow_html=True)
    st.markdown(
        "<div style='height:3px'></div>",
        unsafe_allow_html=True
    )
    with st.container(border=True):

        st.subheader("📄 Upload Resume")
        st.caption(
            "Upload a PDF resume to receive AI-powered feedback."
        )

        st.write("")

        uploaded_file = st.file_uploader(
            "",
            type="pdf",
            label_visibility="collapsed"
        )

        submit_button = st.button(
            "Analyze Resume",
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
        st.error("Unable to read the uploaded PDF.")
        st.stop()

    if not text.strip():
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
        st.error(str(e))
        st.stop()
    except Exception:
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
            project_button = st.button("Recommend Portfolio Projects", use_container_width=True)
        with col2:
            rewrite_button = st.button("Rewrite Resume", use_container_width=True)

    context = st.session_state.context
    with st.expander(expanded=True, label="📊 Resume Analysis"):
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
                    st.write(f"✓ {s}")

            with col2:
                st.warning("Weaknesses")
                for w in context["analysis"].get("weaknesses", []):
                    st.write(f"⚠ {w}")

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
            st.caption("How to upskill ⬆")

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
        if not context.get("projects"):
            with st.spinner("Searching for suitable projects..."):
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
        with st.expander(expanded=True, label="💡 Project Recommendations"):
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
        if not context.get("rewrite"):
            with st.spinner("Rewriting Resume..."):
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
            st.warning(resume_info["error"])
        else:
            resume = resume_info.get("rewritten_resume")
            if not resume:
                st.error("Resume rewrite could not be generated.")
                st.stop()

        with st.expander(expanded=True, label="📝 Resume Rewrite"):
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
                    "📥 Download Rewritten Resume",
                    formatted,
                    "rewritten_resume.txt",
                    mime="text/plain",
                    use_container_width=True
                )

            header = resume.get("header", {})

            st.markdown(f"# {header.get('name', "")}")

            if header.get("headline"):
                st.caption(header["headline"])

            st.write(
                " | ".join(
                    filter(
                        None,
                        [
                            header.get("location", ""),
                            header.get("phone", ""),
                            header.get("email", "")
                        ]
                    )
                )
            )

            if header.get("links"):
                cols = st.columns(len(header["links"]))

                for col, link in zip(cols, header["links"]):
                    col.link_button(link["label"], link["url"])

            st.write(resume.get("professional_summary", ""))

            for section in resume.get("sections", []):
                st.markdown(f"## {section.get('title', "")}")

                match section["section_type"]:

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
                            st.error(change.get("original", ""), icon="❌")
                            st.success(change.get("improved", ""), icon="✅")
                            st.caption(change.get("reason", ""))
                except Exception:
                    st.warning("Couldn't display change log.")

    # ---- Search Job section (More fields asking about needs + Agent + Function Calling: Google Search+Adzuna+RemoteOk)-----

    # ---- Job Description section (Match Score + Improvements + Resume Tailoring)