# AI Resume Analyzer

Upload a PDF resume to get feedback on its content, formatting and compatibility with applicant tracking systems (ATS). The app also identifies skill gaps, recommends portfolio projects and generates a rewritten resume you can download as a PDF or Word document.

## Live Demo

🌐 **Streamlit App:** <https://resume-reviewer-18.streamlit.app/>

## Screenshots

### Home

![Home](images/home.png)

### Resume Analysis

![Analysis](images/analysis.png)

---

## Features

### Resume Parsing

PyMuPDF extracts text from the uploaded PDF. The parsing agent organizes the candidate’s profile, education, work experience, skills, projects, certifications, achievements and professional links.

### Resume Analysis

The analysis agent summarizes the resume, scores the candidate’s experience and highlights strengths, weaknesses, missing sections and formatting issues.

### Skill Gap Analysis

The skill gap agent scores the candidate’s technical skills, identifies gaps and recommends what to learn next based on their experience and field.

### ATS Analysis (RAG)

The ATS agent estimates how reliably a parser can read the resume. It uses 16 checks across seven areas and scales the result to **100 points** based on the applicable checks. These cover text extraction, layout and reading order, section boundaries, field recognition, dates, skill names and contact details.

The dashboard shows what affected the score and lists optional improvements separately. For example, a sidebar can cost points if it interrupts the reading order. Small but readable text may prompt a suggestion without a deduction. You can compare parsed fields with the extracted text and follow each finding to the [reviewed guidance](knowledge_base/ats_v2/sources.json).

The score estimates PDF readability. It does not measure skill proficiency, compare the resume with a job description or predict hiring outcomes.

See the [scoring rules and limitations](ARCHITECTURE.md#agent-4--ats-analysis-rag).

### Portfolio Project Recommendations

The project agent uses skill gaps to guide a Tavily search. It filters duplicate resources and recommends projects that build on the candidate’s experience.

### Resume Rewrite

Choose a single-column layout and preview the rewritten resume before downloading a searchable **PDF** or editable **DOCX**. Switching layouts reuses the same rewrite. It changes section order while preserving the order of entries within each section.

| Layout | Emphasis | Design reference |
| --- | --- | --- |
| Engineering Classic | Education, experience and projects | [Jake’s Resume](https://www.overleaf.com/latex/templates/jakes-resume/syzfjbzwjncs) |
| Academic Record | Education and publications | [Harvard PhD resume examples](https://careerservices.fas.harvard.edu/resources/resumes-cover-letters-for-phd-students/) |
| Business Professional | Experience and qualifications | [Harvard bullet point template](https://careerservices.fas.harvard.edu/resources/bullet-point-resume-template/) |

**Sections & feedback** pairs each rewritten section with the original wording and reasons for edits. **Overview & tips** summarizes recommendations. Neither appears in downloads. Review names, dates and claims before submitting a resume.

---

## Architecture Overview

```
                    PDF Upload
                        │
                PyMuPDF Extraction
                        │
            ① Information Extraction
                        │
                ② Resume Analysis
                        │
            ┌───────────┴───────────┐
            ▼                       ▼
       ③ Skill Gap           ④ ATS Analysis
            │                       │
            │                 ChromaDB + RAG
            └───────────┬───────────┘
                        ▼
                Results Dashboard
                        │
            ┌───────────┴───────────┐
            ▼                       ▼
       ⑤ Project                ⑥ Resume
      Recommendations             Rewrite
            │                       │
       Tavily Search          Preview and export
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for details.

---

## Tech Stack

**Frontend**
- Streamlit

**Backend**
- Python

**LLM**
- Google Gemini 3.1 Flash Lite (Primary)
- Google Gemini 3.5 Flash Lite (Fallback)

**RAG**
- ChromaDB
- Local topic vectors and [reviewed passages](knowledge_base/ats_v2/chunks.json)

**Search**
- Tavily Search API

**Concurrency**
- ThreadPoolExecutor

**Environment**
- python-dotenv

---

## Installation

Clone the repository

```bash
git clone https://github.com/aparajaya18-star/Resume-Analyzer
cd Resume-Analyzer
```

Install dependencies

```bash
pip install -r requirements.txt
```

Create a `.env` file

```text
GEMINI_API_KEY=your_key
TAVILY_API_KEY=your_key
```

Run the offline tests with `python -m unittest discover`.

Run the application

```bash
streamlit run app.py
```

---

## Project Structure

```
Resume-Analyzer/
│
├── agents/
│   ├── information_extraction.py
│   ├── resume_analysis.py
│   ├── skill_gap.py
│   ├── ats_agent.py
│   ├── ats_score.py
│   ├── project_recommendation.py
│   └── resume_rewrite.py
│
├── rag/
├── renderers/
├── schemas/
├── templates/
├── utils/
├── knowledge_base/ats_v2/
├── app.py
├── orchestrator.py
├── ARCHITECTURE.md
├── requirements.txt
└── README.md
```

---

## Future Improvements

- Job matching
- Resume tailoring for job descriptions
- Interview preparation agent
- Cover letter generation
- Additional knowledge bases
- Support for DOCX resumes

---

## Error Handling and Recovery

The app retries temporary API failures with increasing delays. Generation requests use `gemini-3.1-flash-lite` by default. After a rate limit (HTTP 429) or server error, the next attempt uses `gemini-3.5-flash-lite` within the same retry budget.

| Stage | Extra attempts per request | If the stage fails |
| --- | --- | --- |
| Information extraction | 5 | Retry analysis with the same upload |
| Resume analysis | 4 | Retry analysis with the same upload |
| Skill gap or ATS analysis | 3 for generation | Keep the successful results and identify the missing section |
| Project recommendations or resume rewrite | 2 | Show a message and let the user retry that tool |

Both additional tools require all four analysis stages to succeed. If a section is missing, select **Analyze Resume** to run the analysis again.

---

## License

This application was initially developed as the capstone project for the TDA Gen AI and Agentic AI Bootcamp. I continued to expand it as a personal project after the bootcamp.
