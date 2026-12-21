import logging
from concurrent.futures import ThreadPoolExecutor

from agents.ats_agent import ats_rag_agent
from agents.information_extraction import extract_information
from agents.resume_analysis import resume_analysis_agent
from agents.skill_gap import skill_gap_agent
from utils.builder import build_context
from utils.timer import timed_step


class AnalysisError(Exception):
    """A required stage failed. Only the stage name is safe to display."""


def run_pipeline(text, file_metadata, progress=None):
    context = {
        "input": {"resume_text": text, "metadata": file_metadata},
        "skills": {}, "ats": {}, "projects": {}, "rewrite": {},
        "errors": {},
    }

    stage = "Information extraction"
    try:
        if progress:
            progress("Extracting resume information...")
        context["parsed"] = timed_step(stage, extract_information, text)
        stage = "Resume analysis"
        if progress:
            progress("Analyzing resume...")
        context["analysis"] = timed_step(
            stage, resume_analysis_agent, build_context("analysis", context)
        )
    except Exception as exc:
        logging.error("%s failed (%s)", stage, type(exc).__name__)
        raise AnalysisError(stage) from exc

    if progress:
        progress("Analyzing skills and ATS compatibility...")

    def analyze_skills():
        return skill_gap_agent(build_context("skill", context))

    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = {
            "skills": ("Skill gap analysis", executor.submit(timed_step, "Skill Gap", analyze_skills)),
            "ats": ("ATS analysis", executor.submit(timed_step, "ATS", ats_rag_agent, context)),
        }
        for key, (label, future) in jobs.items():
            try:
                context[key] = future.result()
            except Exception as exc:
                logging.warning("%s failed (%s)", label, type(exc).__name__)
                context["errors"][key] = f"{label} is unavailable at the moment."

    return context
