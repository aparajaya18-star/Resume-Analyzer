# AI Resume Analyzer

An AI-powered resume analysis application that uses **agentic workflows**, **Retrieval-Augmented Generation (RAG)**, **LLMs**, and **web search** to provide personalized resume feedback and portfolio recommendations.

The application analyzes a resume PDF, evaluates its strengths and weaknesses, identifies skill gaps, reviews ATS compatibility using a dedicated knowledge base, and recommends portfolio projects tailored to the candidate's background.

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
- Extracts structured information from uploaded resumes
- Identifies:
  - Candidate profile
  - Education
  - Work experience
  - Skills
  - Projects
  - Certifications
  - Achievements
  - Professional links

### Resume Analysis
Provides recruiter-style feedback including:
- Executive summary
- Resume strengths
- Resume weaknesses
- Experience score
- Missing resume sections
- Formatting suggestions

### Skill Gap Analysis
Evaluates the candidate's technical profile and provides:
- Skill score
- Resume skill gaps
- Personalized learning recommendations
- Prioritized technologies to learn

### ATS Analysis (RAG)
Uses Retrieval-Augmented Generation with a curated ATS knowledge base to evaluate:
- ATS compatibility score
- Formatting issues
- Missing sections
- Keyword coverage
- Actionable ATS improvements

### Portfolio Project Recommendation
Uses a multi-step agent workflow to:
- Generate intelligent search queries
- Search the web for high-quality project ideas
- Filter duplicate and low-quality resources
- Recommend portfolio projects tailored to the candidate

### Error handling and recovery

The app retries temporary API failures with increasing delays. Generation requests use `gemini-3.1-flash-lite` by default. After a rate limit (HTTP 429) or server error, the next attempt uses `gemini-3.5-flash-lite` within the same retry budget.

| Stage | Extra attempts per request | If the stage fails |
| --- | --- | --- |
| Information extraction | 5 | Retry analysis with the same upload |
| Resume analysis | 4 | Retry analysis with the same upload |
| Skill gap or ATS analysis | 3 for generation, 2 for embeddings | Keep the successful results and identify the missing section |
| Project recommendations or resume rewrite | 2 | Show a message and let the user retry that tool |

Both additional tools require all four analysis stages to succeed. If a section is missing, select **Analyze Resume** to run the analysis again.

### Resume rewrite and downloads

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
PDF → Information extraction → Resume analysis
                                      │
                       ┌──────────────┴──────────────┐
                  Skill gap                     ATS (RAG)
                       └──────────────┬──────────────┘
                            Both results available
                                      │
                 ┌────────────────────┴─────────────────┐
         Portfolio projects                      Resume rewrite
       Tavily search + selection              Preview · PDF · DOCX
```

A more detailed explanation is available in **ARCHITECTURE.md**.

---

## Tech Stack

**Frontend**
- Streamlit

**Backend**
- Python

**LLM**
- Google Gemini 3.1 Flash Lite with Gemini 3.5 Flash Lite fallback

**RAG**
- ChromaDB
- Gemini Embeddings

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
git clone https://github.com/aparajaya18-star/Resume-Reviewer
cd Resume-Reviewer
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

Gemini is required for analysis. Tavily is only needed for project recommendations. Optionally override the generation models with `GEMINI_MODEL` and `GEMINI_FALLBACK_MODEL`.

Jinja2 produces the preview. WeasyPrint renders PDFs when its [native dependencies](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation) are available. Otherwise PyMuPDF renders the same HTML. Word exports use python-docx. Fonts and page breaks can vary across formats.

Run the offline tests with `python -m unittest discover`.

Run the application

```bash
streamlit run app.py
```

---

## Project Structure

```
resume-reviewer/
│
├── agents/
│   ├── information_extraction.py
│   ├── resume_analysis.py
│   ├── skill_gap.py
│   ├── ats_agent.py
│   ├── project_recommendation.py
│   └── resume_rewrite.py
│
├── rag/
├── renderers/
├── schemas/
├── templates/
├── utils/
├── data/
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

## License

This project was developed as the final capstone project for the TDA Gen AI and Agentic AI Bootcamp.
