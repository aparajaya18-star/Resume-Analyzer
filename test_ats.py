from io import BytesIO
from streamlit.testing.v1 import AppTest
import unittest
from unittest.mock import patch

import pymupdf

from agents.ats_agent import assess, ats_rag_agent
from rag.database import passages, retrieve
from renderers.layout import STYLES, layout
from renderers.pdf import pdf_bytes, template
from test_renderers import SAMPLE
from utils.pdf import load_pdf


TEXT = ("Maya Chen | maya@example.org\nEducation\nCentral University\n"
        "Experience\nData Engineer at City Transit Lab\nBuilt daily reports for 12 routes using Python and SQL.")


class ATSChecks(unittest.TestCase):
    def test_metadata_and_topic_retrieval(self):
        for doc in passages():
            for key in ("source", "title", "date", "license", "format", "concepts", "facet", "rank"):
                self.assertTrue(doc[key])
            self.assertTrue(doc["url"].startswith("https://"))
            self.assertTrue(100 <= len(doc["content"].split()) <= 200)
        for topic, expected in [("columns", "howard"), ("fields", "bullhorn"),
                                ("keywords", "myths"), ("skills", "wiki"),
                                ("definition", "resume"), ("text_layer", "lever"),
                                ("fragmentation", "greenhouse")]:
            self.assertEqual(retrieve([topic])[0]["publisher"], expected)
        self.assertEqual(retrieve(["unknown"]), [])

    @patch("agents.ats_agent.call_gemini")
    def test_round_trip_both_pdf_engines(self, api):
        from renderers.pdf import weasy_engine
        for engine in (None, weasy_engine()):
            for style in STYLES.values():
                with self.subTest(style=style.reference, engine=engine):
                    with patch("renderers.pdf.weasy_engine", return_value=engine):
                        pdf = pdf_bytes(template.render(**layout(SAMPLE, style)))
                    diagnostics = {}
                    text, _ = load_pdf(BytesIO(pdf), diagnostics=diagnostics)
                    for expected in ("maya@example.org", "City Transit Lab", "30%", "Volunteer Mentor"):
                        self.assertIn(expected, text)
                    result = ats_rag_agent({"input": {"resume_text": text, "metadata": diagnostics}})
                    self.assertEqual(result["checks"], [])
                    self.assertEqual(result["ats_score"], 10)
        api.assert_not_called()

    def test_observable_damage_and_insufficient_text(self):
        self.assertIsNone(assess("Only a title", {})[0])
        self.assertEqual(assess(TEXT, {}), (10, []))
        self.assertEqual(assess(TEXT + "\nE X P E R I E N C E", {})[0], 8)
        self.assertEqual(assess(TEXT + "\ufffd" * 8, {})[0], 6)
        self.assertEqual(assess(TEXT.replace("maya@example.org", ""), {})[0], 10)

    def test_image_page_and_blank_page(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_textbox(page.rect, TEXT)
            pix = page.get_pixmap()
            pdf.new_page().insert_image(pymupdf.Rect(0, 0, 595, 842), pixmap=pix)
            pdf.new_page()
            metadata = {}
            text, pages = load_pdf(BytesIO(pdf.tobytes()), diagnostics=metadata)
        self.assertEqual(pages, 3)
        self.assertEqual(metadata["image_pages_without_text"], [2])
        self.assertEqual(assess(text, metadata)[0], 6)

    def test_page_numbers_do_not_hide_scanned_pages(self):
        with pymupdf.open() as pdf:
            first = pdf.new_page()
            first.insert_textbox(first.rect, TEXT)
            pix = first.get_pixmap()
            for footer in ("Page 2", "3 / 5", "4 of 5", "5"):
                page = pdf.new_page()
                page.insert_image(page.rect, pixmap=pix)
                page.insert_text((40, 810), footer)
            metadata = {}
            text, _ = load_pdf(BytesIO(pdf.tobytes()), diagnostics=metadata)
        self.assertIn("Page 2", text)
        self.assertEqual(metadata["image_pages_without_text"], [2, 3, 4, 5])
        self.assertEqual(assess(text, metadata)[0], 6)

    def test_parallel_text_requests_review_without_assuming_loss(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for x in (30, 320):
                page.insert_textbox(pymupdf.Rect(x, 50, x + 200, 500), TEXT)
            metadata = {}
            text, _ = load_pdf(BytesIO(pdf.tobytes()), diagnostics=metadata)
        score, checks = assess(text, metadata)
        self.assertEqual(score, 10)
        self.assertEqual(checks[0]["topic"], "columns")

    @patch("agents.ats_agent.call_gemini", return_value={"check_0": "Verify the text.", "ats_score": 1})
    def test_recruiter_advice_and_llm_cannot_lower_score(self, api):
        context = {"input": {"resume_text": TEXT + "\nS K I L L S", "metadata": {}},
                   "analysis": {"missing_sections": ["GitHub", "certifications", "summary"]}}
        result = ats_rag_agent(context)
        self.assertEqual(result["ats_score"], 8)
        self.assertEqual(result["checks"][0]["reference"], "partial-parse")
        self.assertNotIn("maya@example.org", str(api.call_args))
        self.assertNotIn("GitHub", str(api.call_args))

    @patch("agents.ats_agent.call_gemini", return_value={"check_0": "Check the image page."})
    def test_evidence_on_dashboard(self, api):
        source = {"resume_text": TEXT, "metadata": {"image_pages_without_text": [2]}}
        result = ats_rag_agent({"input": source})
        app = AppTest.from_file("app.py", default_timeout=10)
        app.session_state["context"] = dict(input=source, parsed={"identified_skills": []},
                                            analysis={"experience_level": 6},
                                            skills={"skill_score": 7}, ats=result)
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any(m.label == "PDF readability estimate" and m.value == "6 / 10"
                            for m in app.metric))
        self.assertTrue(any("help.lever.co" in m.value for m in app.markdown))
        self.assertTrue(any(t.value == TEXT for t in app.text))
