from io import BytesIO
from streamlit.testing.v1 import AppTest
import unittest
from unittest.mock import patch

import pymupdf

from agents.ats_agent import QUALITATIVE, ats_rag_agent
from agents.ats_score import CATEGORIES, CRITERIA, grade, local_checks, verification
from rag.database import passages, retrieve
from renderers.layout import STYLES, layout
from renderers.pdf import pdf_bytes, template
from test_renderers import SAMPLE
from utils.pdf import load_pdf


TEXT = ("Maya Chen | maya@example.org\nEducation\nCentral University\n"
        "Experience\nData Engineer at City Transit Lab\nBuilt daily reports for 12 routes using Python and SQL.")


def audit(quote="Maya Chen"):
    return {**{key: dict(status="pass", confidence="high", quote=quote,
                         observation=f"Clear {key}", advice="") for key in QUALITATIVE},
            "omissions": []}


def assess(text, metadata):
    checks = local_checks(text, metadata, {})
    return grade(checks, set(), sum(c.isalnum() for c in text) >= 100)[0], checks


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
        api.return_value = audit()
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
                    self.assertTrue(result["strengths"])
                    self.assertTrue(result["checks"])
                    self.assertFalse(result["issues"])
                    self.assertEqual(result["ats_score"], 100)
        self.assertEqual(api.call_count, 6)

    def test_observable_damage_and_insufficient_text(self):
        self.assertIsNone(assess("Only a title", {})[0])
        self.assertEqual(assess(TEXT, {}), (100, []))
        self.assertEqual(assess(TEXT + "\nE X P E R I E N C E", {})[0], 99.6)
        self.assertEqual(assess(TEXT + "\ufffd" * 8, {})[0], 98)
        self.assertEqual(assess(TEXT.replace("maya@example.org", ""), {})[0], 98.4)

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
        self.assertEqual(assess(text, metadata)[0], 95.2)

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
        self.assertEqual(assess(text, metadata)[0], 91)

    def test_sidebar_interrupts_heading(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for x, y, label in [(25, 40, "Contact"), (225, 45, "Candidate Name"),
                                (25, 80, "Profile link"), (225, 100, "Experience"),
                                (25, 120, "Top Skills"), (25, 150, "Python"),
                                (25, 175, "Research"), (225, 195, "Engineer at Company")]:
                page.insert_text((x, y), label)
            meta = {}
            text, _ = load_pdf(BytesIO(pdf.tobytes()), diagnostics=meta)
        self.assertEqual(meta["interruptions"], [(1, "Experience", "Top Skills")])
        self.assertEqual(local_checks(text, meta, {})[0]["status"], "minor")

    @patch("agents.ats_agent.call_gemini")
    def test_duplicate_reading_order_feedback(self, api):
        response = audit()
        response["reading_order"].update(status="minor", quote="Experience")
        api.return_value = response
        meta = {"interruptions": [(1, "Experience", "Top Skills")]}
        result = ats_rag_agent({"input": {"resume_text": TEXT, "metadata": meta}})
        self.assertEqual(len([c for c in result["checks"] if c["criterion"] == "reading_order"]), 1)

    def test_profile_number_is_not_phone(self):
        for url in ("linkedin.com/in/person-123456789", "www.linkedin.com/in/user-\n123456789"):
            findings = local_checks(url, {}, {})
            self.assertTrue(any(c["criterion"] == "reachability" for c in findings))
            self.assertFalse(any(c["criterion"] == "reachability"
                                 for c in local_checks(url + "\n+1 212 555 0100", {}, {})))

    def test_dense_readable_type_only_advisory(self):
        findings = local_checks(TEXT, {"dominant_size": 9, "peak_words": 450}, {})
        self.assertEqual(findings[0]["status"], "review")
        self.assertEqual(grade(findings, set(), True)[0], 100)

    def test_parallel_text_requests_review_without_assuming_loss(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for x in (30, 320):
                page.insert_textbox(pymupdf.Rect(x, 50, x + 200, 500), TEXT)
            metadata = {}
            text, _ = load_pdf(BytesIO(pdf.tobytes()), diagnostics=metadata)
        score, checks = assess(text, metadata)
        self.assertEqual(score, 100)
        self.assertEqual(checks[0]["topic"], "columns")

    @patch("agents.ats_agent.call_gemini", return_value={**audit(), "ats_score": 1})
    def test_recruiter_advice_and_llm_cannot_lower_score(self, api):
        context = {"input": {"resume_text": TEXT + "\nS K I L L S", "metadata": {}},
                   "analysis": {"missing_sections": ["GitHub", "certifications", "summary"]}}
        result = ats_rag_agent(context)
        self.assertEqual(result["ats_score"], 99.5)
        self.assertEqual(result["checks"][0]["reference"], "partial-parse")
        self.assertIn(TEXT, api.call_args.args[0]["resume"])
        self.assertNotIn("GitHub", str(api.call_args))

    @patch("agents.ats_agent.call_gemini", return_value=audit())
    def test_evidence_on_dashboard(self, api):
        source = {"resume_text": TEXT, "metadata": {"image_pages_without_text": [2]}}
        result = ats_rag_agent({"input": source})
        app = AppTest.from_file("app.py", default_timeout=10)
        app.session_state["context"] = dict(input=source, parsed={"identified_skills": []},
                                            analysis={"experience_level": 6},
                                            skills={"skill_score": 7}, ats=result)
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any(m.label == "ATS compatibility estimate" and m.value == "89.7 / 100"
                            for m in app.metric))
        self.assertTrue(any("help.lever.co" in m.value for m in app.markdown))
        self.assertTrue(any(t.value == TEXT for t in app.text))

    def test_weights_deduplication_and_exclusions(self):
        for key, (_, weight, _) in CATEGORIES.items():
            self.assertEqual(sum(c[2] for c in CRITERIA.values() if c[0] == key), weight)
        findings = [dict(criterion="identity", status=s) for s in ("minor", "partial", "partial")]
        score, rows = grade(findings, {"association"}, True)
        self.assertEqual(score, 95.9)
        self.assertEqual(sum(r["weight"] for r in rows), 97)
        self.assertEqual(next(r["points"] for r in rows if r["key"] == "fields"), 16)
        self.assertIsNone(grade([], set(QUALITATIVE), True)[0])
        findings.append(dict(criterion="pairing", status="major"))
        self.assertEqual(grade(findings, set(), True)[0], 88.5)
        self.assertEqual(grade([dict(criterion="coverage", status="fail")], set(), True)[0], 88)

    @patch("agents.ats_agent.call_gemini")
    def test_confidence_evidence_and_duplicate_quotes(self, api):
        response = audit()
        for k in ("labels", "reading_order", "association", "separation"):
            response[k].update(status="partial", advice="Check this text.")
        response["association"].update(confidence="low", quote="Central University")
        response["separation"]["quote"] = "invented text"
        api.return_value = response
        result = ats_rag_agent({"input": {"resume_text": TEXT, "metadata": {}}})
        self.assertEqual(len(result["issues"]), 1)
        self.assertEqual(result["ats_score"], 94.9)
        self.assertEqual(result["categories"][5]["criteria"][0]["status"], "na")
        self.assertEqual(result["categories"][4]["criteria"][2]["status"], "pass")
        api.assert_called_once()

    @patch("agents.ats_agent.call_gemini")
    def test_omissions_are_advisory_and_checked(self, api):
        response = audit()
        response["omissions"] = [dict(field="skill", quote=q) for q in ("SQL", "Python", "Java")]
        api.return_value = response
        result = ats_rag_agent({"input": {"resume_text": TEXT, "metadata": {}},
                                "parsed": {"identified_skills": ["Python", "Go"]}})
        self.assertEqual(result["omissions"], [dict(field="skill", quote="SQL")])
        self.assertEqual(result["verification"][0]["review"], ["Go"])
        self.assertEqual(result["ats_score"], 100)

    @patch("agents.ats_agent.call_gemini")
    def test_skill_evidence_scope(self, api):
        response = audit()
        response["spelling"].update(status="minor", quote="Major: Sales and Marketi")
        api.return_value = response
        result = ats_rag_agent({"input": {"resume_text": TEXT + "\nMajor: Sales and Marketi\nPythonSQLExcel",
                                          "metadata": {}},
                                "parsed": {"identified_skills": ["Sales", "Python", "SQL", "Excel"]}})
        self.assertEqual([(c["criterion"], c["status"]) for c in result["checks"]
                          if c["category"] == "skills"], [("separation", "partial")])

    def test_technical_skill_boundaries(self):
        row = verification("C++ and PostgreSQL", {"identified_skills": ["C++", "SQL"]})[0]
        self.assertEqual(row["matched"], ["C++"])
        self.assertEqual(row["review"], ["SQL"])

    def test_reversed_dates_and_typography(self):
        parsed = {"work_experience": [{"duration": "2022 – 2020"}]}
        flags = local_checks(TEXT + " 2022 - 2020", {"small_text_pct": 60}, parsed)
        self.assertEqual({c["category"] for c in flags}, {"dates", "layout"})
        self.assertEqual(grade(flags, set(), True)[0], 97.3)

    @patch("agents.ats_agent.call_gemini")
    def test_short_input_withholds_score(self, api):
        result = ats_rag_agent({"input": {"resume_text": "Only a title", "metadata": {}}})
        self.assertIsNone(result["ats_score"])
        api.assert_not_called()

    def test_link_placeholder_uses_actual_pdf_annotations(self):
        for linked in (True, False):
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_text((50, 50), "LinkedIn Link")
                if linked:
                    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(50, 35, 130, 55),
                                      "uri": "https://www.linkedin.com/in/example"})
                meta = {}
                text, _ = load_pdf(BytesIO(doc.tobytes()), diagnostics=meta)
            self.assertEqual(meta["linkedin_link"], linked)
            checks = local_checks(TEXT + " " + text, meta, {})
            self.assertEqual(grade(checks, set(), True)[0], 100 if linked else 99.9)

    def test_date_reversal_detected_even_when_parser_skips_it(self):
        findings = local_checks(TEXT + " 2023 – 2021", {}, {})
        self.assertEqual(findings[0]["category"], "dates")

    def test_skill_usage_is_outside_ats_scope(self):
        parsed = {"identified_skills": ["Python 3", "Django"], "section_headings": ["Skills"],
                  "identified_projects": [{"name": "Reports"}]}
        findings = local_checks(TEXT + "\nSkills\nPython 3 and Django", {}, parsed)
        self.assertEqual(findings, [])

    def test_severity_only_changes_the_affected_criterion(self):
        expected = [100, 98.5, 96, 92.5, 90]
        for status, score in zip(("pass", "minor", "partial", "major", "fail"), expected):
            actual, rows = grade([dict(criterion="pairing", status=status)], set(), True)
            self.assertEqual(actual, score)
            self.assertEqual(rows[3]["criteria"][0]["points"], 10)
