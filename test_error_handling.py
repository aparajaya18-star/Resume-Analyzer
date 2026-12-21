import os
import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

import orchestrator
from utils.agent_call import call_gemini
from utils.retry import retry_api


class ErrorHandlingTests(unittest.TestCase):
    @patch("utils.retry.time.sleep")
    def test_retry_limits(self, sleep):
        for retries in (2, 3, 4, 5):
            operation = Mock(side_effect=TimeoutError)
            with self.assertRaises(TimeoutError):
                retry_api(operation, retries=retries)
            self.assertEqual(operation.call_count, retries + 1)

    @patch("utils.retry.time.sleep")
    @patch.dict(os.environ, GEMINI_MODEL="primary", GEMINI_FALLBACK_MODEL="backup")
    @patch("utils.agent_call.get_gemini_client")
    def test_fallback_after_invalid_response(self, client, sleep):
        generate = client.return_value.models.generate_content
        generate.side_effect = [TimeoutError(), Mock(text="{}"), Mock(text='{"ok": true}')]
        schema = {"type": "object", "required": ["ok"]}
        self.assertEqual(call_gemini({}, "test", schema), {"ok": True})
        self.assertEqual([c.kwargs["model"] for c in generate.call_args_list],
                         ["primary", "primary", "backup"])

    @patch("orchestrator.build_context", return_value={})
    @patch("orchestrator.extract_information")
    @patch("orchestrator.resume_analysis_agent")
    @patch("orchestrator.ats_rag_agent")
    @patch("orchestrator.skill_gap_agent")
    def test_required_failures(self, skills, ats, analysis, parser, build):
        parser.side_effect = TimeoutError
        with self.assertRaisesRegex(orchestrator.AnalysisError, "Information extraction"):
            orchestrator.run_pipeline("text", {})
        analysis.assert_not_called()
        parser.side_effect = None
        analysis.side_effect = TimeoutError
        with self.assertRaisesRegex(orchestrator.AnalysisError, "Resume analysis"):
            orchestrator.run_pipeline("text", {})
        skills.assert_not_called()
        ats.assert_not_called()

    @patch("orchestrator.build_context", return_value={})
    @patch("orchestrator.extract_information", return_value={"identified_skills": ["Python"]})
    @patch("orchestrator.resume_analysis_agent", return_value={"experience_level": 6})
    @patch("orchestrator.ats_rag_agent", return_value={"ats_score": 8})
    @patch("orchestrator.skill_gap_agent", return_value={"skill_score": 7})
    def test_partial_dashboard(self, skills, ats, analysis, parser, build):
        for failed in ({"skills"}, {"ats"}, {"skills", "ats"}, set()):
            skills.side_effect = TimeoutError if "skills" in failed else None
            ats.side_effect = TimeoutError if "ats" in failed else None
            context = orchestrator.run_pipeline("text", {})
            self.assertEqual(set(context["errors"]), failed)
            app = AppTest.from_file("app.py")
            app.session_state["context"] = context
            app.run()
            self.assertFalse(app.exception)
            labels = {metric.label for metric in app.metric}
            self.assertIn("Experience", labels)
            self.assertEqual("Skills" in labels, "skills" not in failed)
            self.assertEqual("ATS" in labels, "ats" not in failed)
            self.assertEqual([b.disabled for b in app.button[-2:]], [bool(failed)] * 2)

    @patch("agents.project_recommendation.project_recommendation_agent", side_effect=TimeoutError)
    @patch("agents.resume_rewrite.rewrite_agent", side_effect=TimeoutError)
    def test_tool_errors(self, rewrite, projects):
        app = AppTest.from_file("app.py")
        app.session_state["context"] = {
            "parsed": {"identified_skills": ["Python"]}, "analysis": {"experience_level": 6},
            "ats": {"ats_score": 8}, "skills": {"skill_score": 7},
        }
        app.run()
        app.button[-2].click().run()
        app.button[-1].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(sum("Try again later" in w.value for w in app.warning), 2)


    @patch("streamlit.file_uploader")
    @patch("utils.pdf.load_pdf", return_value=("text", 1))
    @patch("orchestrator.run_pipeline")
    def test_retry_button(self, pipeline, load, upload):
        upload.return_value.name = "example.pdf"
        pipeline.side_effect = [
            orchestrator.AnalysisError("Resume analysis"),
            {"parsed": {"identified_skills": ["Python"]}, "analysis": {"experience_level": 6},
             "ats": {}, "skills": {}, "errors": {"ats": "Unavailable", "skills": "Unavailable"}},
        ]
        app = AppTest.from_file("app.py").run()
        app.button[0].click().run()
        self.assertIn("Resume analysis failed", app.error[0].value)
        self.assertEqual(app.button[-1].label, "Retry analysis")
        app.button[-1].click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(pipeline.call_count, 2)
        self.assertEqual(app.metric[0].label, "Experience")
