import unittest
from io import BytesIO
from unittest.mock import Mock, patch

import jsonschema
import pymupdf
from docx import Document
from streamlit.testing.v1 import AppTest

from agents.resume_rewrite import RESPONSE_SCHEMA
from renderers.layout import STYLES, layout
from renderers.pdf import pdf_bytes, template
from renderers.word import docx_bytes
from utils.agent_call import call_gemini


def section(title, kind, **item):
    return dict(title=title, section_type=kind, content=[item])


SAMPLE = dict(
    header=dict(name="Maya Chen", headline="Data Engineer", location="Boston, MA",
                phone="555-0100", email="maya@example.org",
                links=[dict(label="Portfolio", url="https://example.org/maya")]),
    professional_summary="Data engineer building reliable reporting tools for public transit teams.",
    sections=[
        section("Experience", "experience", company="City Transit Lab", role="Data Engineer",
                duration="2022 – Present", location="Boston, MA",
                bullets=["Built daily reports for 12 routes using Python and SQL.",
                         "Reduced manual reconciliation time by 30% with automated checks."]),
        section("Education", "education", institution="Central University", degree="BS, Statistics",
                duration="2018 – 2022", location="Boston, MA", details=["Honors in statistics"]),
        section("Projects", "projects", name="Route Explorer", tech_stack=["Python", "SQLite"],
                duration="2024", url="", bullets=["Mapped service gaps across the city."]),
        section("Publications", "publications", citation="Chen, M. (2023). Transit Access. City Journal.", url=""),
        section("Skills", "skills", category="Languages", items=["Python", "SQL"]),
        section("Certifications", "certifications", name="Data Management", issuer="Transit Lab", date="2024"),
        section("Service", "generic", heading="Volunteer Mentor", description="Community workshops", bullets=[]),
    ],
)
INFO = dict(rewritten_resume=SAMPLE, changes=[dict(section="Experience", original="Worked on data",
            improved="Built daily reports", reason="Specific scope", change_type="Clarity", severity="Minor")],
            overview=dict(resume_quality="Strong", summary="Good scope", major_changes=[]), additional_tips=[])


class RenderingTests(unittest.TestCase):
    def test_formats(self):
        jsonschema.validate(INFO, RESPONSE_SCHEMA)
        for style in STYLES.values():
            model = layout(SAMPLE, style)
            html = template.render(**model)
            with pymupdf.open(stream=pdf_bytes(html), filetype="pdf") as pdf:
                text = "".join(p.get_text() for p in pdf)
                self.assertTrue(pdf[0].get_links())
            doc = Document(BytesIO(docx_bytes(**model)))
            word = " ".join(p.text for p in doc.paragraphs)
            for output in (text, word, html):
                for phrase in ("Maya Chen", "Volunteer Mentor", "City Transit Lab", "12 routes", "30%"):
                    self.assertIn(phrase, output)
                positions = [output.index(title.upper()) for title, _ in model["sections"]]
                self.assertEqual(positions, sorted(positions))
                self.assertNotIn("Specific scope", output)

    def test_multipage(self):
        model = layout(dict(SAMPLE, sections=SAMPLE["sections"] * 8), next(iter(STYLES.values())))
        with pymupdf.open(stream=pdf_bytes(template.render(**model)), filetype="pdf") as doc:
            self.assertGreater(len(doc), 1)
            self.assertEqual(sum(p.get_text().count("Volunteer Mentor") for p in doc), 8)

    @patch("agents.resume_rewrite.rewrite_agent")
    def test_preview(self, agent):
        app = AppTest.from_file("app.py", default_timeout=15)
        app.session_state["context"] = dict(parsed={"identified_skills": []}, analysis={"experience_level": 6},
                                         skills={"skill_score": 7}, ats={"ats_score": 8}, rewrite=INFO)
        app.run()
        for style in STYLES:
            app.selectbox[0].select(style).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("download_button")), 2)
            self.assertTrue(any("Specific scope" in t.value for t in app.text))
        agent.assert_not_called()

    @patch("utils.retry.time.sleep")
    @patch("utils.agent_call.get_gemini_client")
    def test_rate_limit(self, client, sleep):
        error = RuntimeError()
        error.code = 429
        generate = client.return_value.models.generate_content
        generate.side_effect = [error, Mock(text='{"ok":true}')]
        with patch.dict("os.environ", {}, clear=True):
            call_gemini({}, "test", {"type": "object"})
        self.assertEqual([c.kwargs["model"] for c in generate.call_args_list],
                         ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"])

    @patch("renderers.view.pdf_bytes", side_effect=RuntimeError)
    def test_pdf_failure_keeps_word_and_preview(self, pdf):
        app = AppTest.from_file("app.py", default_timeout=15)
        app.session_state["context"] = dict(parsed={"identified_skills": []}, analysis={"experience_level": 6},
                                         skills={"skill_score": 7}, ats={"ats_score": 8}, rewrite=INFO)
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("download_button")), 1)
        self.assertTrue(any("PDF export" in w.value for w in app.warning))
        self.assertTrue(any("Specific scope" in t.value for t in app.text))

    @patch("agents.resume_rewrite.rewrite_agent")
    @patch("streamlit.file_uploader")
    @patch("orchestrator.run_pipeline")
    def test_compare_original_and_return(self, pipeline, upload, agent):
        with pymupdf.open() as original:
            for name in ("First page", "Second page"):
                original.new_page().insert_text((50, 50), name)
            pdf = original.tobytes()
            upload.return_value = BytesIO(pdf)
            upload.return_value.name = "original.pdf"
            upload.return_value.type = "application/pdf"
            upload.return_value.size = len(pdf)
        app = AppTest.from_file("app.py", default_timeout=15)
        info = dict(INFO, additional_tips=[dict(priority="High", tip="Check dates")],
                    overview=dict(INFO["overview"], major_changes=["Clarified scope"]))
        pipeline.return_value = dict(parsed={"identified_skills": []}, analysis={"experience_level": 6},
                                     skills={"skill_score": 7}, ats={"ats_score": 8}, rewrite=info, errors={})
        app.run()
        app.button[0].click().run()
        self.assertEqual(app.session_state["original_pdf"], pdf)
        upload.return_value.close()
        upload.return_value = None
        app.selectbox[0].select("Academic Record").run()
        next(b for b in app.button if b.label == "Compare with original").click().run()
        self.assertFalse(app.exception)
        pages = [h.proto.body for h in app.get("html") if "data:image/png;base64," in h.proto.body]
        self.assertEqual(len(pages), 2)
        self.assertIn("Page 1 of 2", pages[0])
        self.assertIn("Page 2 of 2", pages[1])
        next(b for b in app.button if b.label == "Back to rewrite").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(any("data:image/png" in h.proto.body for h in app.get("html")))
        self.assertEqual(app.selectbox[0].value, "Academic Record")
        self.assertEqual(len(app.get("download_button")), 2)
        self.assertEqual(len(app.get("iframe")), 1)
        cards = " ".join(h.proto.body for h in app.get("html"))
        for phrase in ("Check dates", "Clarified scope", "Worked on data", "Built daily reports"):
            self.assertIn(phrase, cards)
        agent.assert_not_called()
