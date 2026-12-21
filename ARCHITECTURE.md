# Architecture

## Overview

The Resume Analyzer is designed as an **agentic AI system** rather than a single large prompt.

Instead of asking one LLM to perform every task simultaneously, the application divides the workflow into specialized agents that communicate through a shared context object.

This approach improves:
- modularity
- maintainability
- consistency
- scalability
- prompt quality

---

# High-Level Workflow

```
Resume PDF
     │
     ▼
Load & Extract Text
     │
     ▼
Information Extraction Agent
     │
     ▼
Resume Analysis Agent
     │
 ┌────┴───────────────┐
 ▼                    ▼
Skill Gap Agent   ATS Agent (RAG)
 └──────┬─────────────┘
        │
        ├──────────────► Resume Rewrite Agent
        │
        ▼
Project Recommendation Workflow
        ▼
Final Results
```

---

# Shared Context

Each agent contributes to a cumulative context object.

```python
context = {
    "input": {},
    "parsed": {},
    "analysis": {},
    "skills": {},
    "ats": {},
    "projects": {},
    "rewrite": {}
}
```

Rather than passing the entire context to every agent, a context builder provides each agent with only the information relevant to its task.

This keeps prompts concise and minimizes unnecessary token usage.

---

# Agent 1 — Information Extraction

## Purpose

Extract structured information from the resume.

Outputs include:

- candidate profile
- education
- work experience
- projects
- skills
- certifications
- achievements
- professional links

This agent acts as the foundation for the rest of the workflow.

---

# Agent 2 — Resume Analysis

Consumes the structured resume information and performs recruiter-style evaluation.

Outputs include:

- strengths
- weaknesses
- experience score
- executive summary
- formatting issues
- missing sections

This separates factual extraction from subjective evaluation.

---

# Agent 3 — Skill Gap Analysis

Evaluates the candidate's technical profile.

Produces:

- skill score
- resume skill gaps
- recommended technologies
- learning priorities

The recommendations are personalized using:

- career stage
- education
- projects
- work experience
- existing skills
- previous analysis

---

# Agent 4 — ATS Analysis (RAG)

The ATS agent combines local PDF checks with one structured Gemini review. It ignores the recruiter score, career stage, optional sections and job fit. The score is a product heuristic, not a vendor benchmark or a hiring prediction.

## Scoring rules and limitations

| Category | Weight | Independent checks and weights |
| --- | ---: | --- |
| Machine readability | 20 | Text layer coverage 12, character integrity 5, word integrity 3 |
| Layout and formatting | 15 | Body text size 5, reading order 10 |
| Section organization | 15 | Recognizable labels 6, boundaries 9 |
| Information extractability | 20 | Distinct field values 10, entry associations 10 |
| Dates and chronology | 10 | Usable values 5, consistent notation 2, association with entries 3 |
| Skill text readability | 15 | Term separation 9, preservation of punctuation and characters 6 |
| Contact accessibility | 5 | Contact method 4, provided link text 1 |

Python calculates credit for each of the 16 checks independently. Only the most severe supported finding counts within one check. A pass earns 100% of that check’s weight. A localized inconvenience earns 85%, partial loss 60%, major loss 25% and total loss zero. For example, the major tier applies to text coverage when at least half of the pages contain images without body text. A single scanned page in a longer document can be a partial loss. Blank pages alone do not trigger this check.

Divide earned points by applicable weight and scale to 100, rounding once to a tenth. Omit the score below 100 alphanumeric characters or 50 applicable points. Inapplicable and unverifiable criteria are excluded. Review notes carry no penalty. Only high-confidence model concerns with a matching excerpt can lower the score. Repeated identical excerpts across model deductions receive one deduction. Related findings with different excerpts can still overlap.

The score measures whether text and field relationships survive extraction. It does not assess expertise, which skills the candidate should have, whether skills are demonstrated in the work history, or employment gaps. Those questions should not affect a parsing score. A skills list is optional. The separate skills agent handles skill assessment.

Direct field comparisons show literal matches, mismatches and possible omissions for review. These counts do not measure recall against ground truth. An abbreviation or parser error alone does not reduce the score. Layout diagnostics cannot identify every table, image, clipping issue or reading-order error. Columns alone and short local phone numbers are advisory. The layout check looks for a heading interrupted by a different column’s heading before its own entries resume. A wrapped LinkedIn URL prompts review. Digits in profile links are excluded when looking for a direct contact method. A dominant body size from 9 to under 10 pt prompts a readability suggestion, with extra spacing advice for pages containing at least 400 words. These typography suggestions carry no deduction.

## Retrieval and generation

The reviewed corpus lives in [knowledge_base/ats_v2](knowledge_base/ats_v2). Each original summary covers a single topic and joins to its source by publisher ID. Quotes belong to the linked sources. Dates indicate publication, update or revision status as labeled. The Howard reference is the SSRN abstract. No Figshare license is assumed.

On first use each process builds a content-versioned, in-memory Chroma collection. Each concept is one binary vector dimension. Inner product finds overlapping tags. The retriever covers observed topics first, breaking ties by editorial source rank and stable passage ID. Guidance covers layout, sections, dates, terminology, fields and parser limitations. Five category-specific passages enter the generation prompt. The FAQ is available for definition queries. This controlled vocabulary requires an explicit tag when adding a check.

For inputs with sufficient text, Gemini receives extracted resume text, parsed field checks, diagnostics and guidance in one assessment request. No PDF bytes are sent by this stage. Python verifies quoted evidence and calculates points. The qualitative judgments can vary on repeat runs. The prior Markdown files in `knowledge_base/ats` and binary database in `data/` are historical artifacts and never enter the index. Restart after editing the JSON files. Run `python -m rag.build_db` to validate and build a temporary index, and `python -m unittest test_ats` for extraction and retrieval regressions.

---

# Agent 5 — Resume Rewrite

The Resume Rewrite agent generates an improved version of the uploaded resume while preserving all factual information.

It combines:

- original resume text
- extracted resume information
- resume analysis
- ATS analysis

to produce:

- ATS-friendly formatting
- improved wording
- standardized section structure
- categorized skills
- explanation of every modification made

The agent is instructed to never invent experience, technologies, projects, achievements, or dates, ensuring that all improvements remain faithful to the original resume.

---

# Agent 6 — Project Recommendation

Project recommendation uses a three-stage agent pipeline.

## Stage 1 — Planning

The LLM generates several focused search queries based on:

- candidate profile
- experience
- projects
- skills
- skill gaps

---

## Stage 2 — Web Search

Generated queries are sent to the Tavily Search API.

Results are:

- collected
- deduplicated
- ranked
- filtered

Preference is given to high-quality technical resources such as:

- GitHub
- Hugging Face
- Kaggle
- Official Documentation

---

## Stage 3 — Project Selection

The final agent receives:

- candidate information
- learning goals
- filtered search results

It selects projects that maximize:

- portfolio value
- resume impact
- skill development
- originality

---

# Parallel Execution

After the Resume Analysis agent completes, the Skill Gap Agent and ATS Agent execute concurrently using ThreadPoolExecutor. The Resume Rewrite agent executes afterwards because it depends on the ATS analysis produced by the RAG pipeline.

```
Resume Analysis
      │
 ┌────┴────┐
 ▼         ▼
Skill     ATS
```

Using `ThreadPoolExecutor` reduces overall pipeline latency since these agents have no dependency on each other.

---

# Structured Outputs

Every LLM response is constrained using JSON schemas.

Benefits:

- predictable outputs
- simpler parsing
- reliable communication between agents
- easier debugging

---

# Design Decisions

## Specialized Agents

Each agent performs one well-defined responsibility.

This keeps prompts smaller and improves consistency.

---

## Context Builder

Only task-specific information is passed to each agent.

Advantages:

- lower token usage
- clearer prompts
- better separation of concerns

---

## Task-specific temperature tuning

Different agents use different sampling temperatures depending on their role. 

Deterministic parsing and RAG-based evaluation use lower temperatures for consistency and factual grounding, while creative tasks such as search query generation use higher temperatures to encourage diverse and relevant recommendations.

---

## Modular Components

Each agent can be developed, tested, and replaced independently without affecting the rest of the pipeline.

---

# Future Work

Potential extensions include:

- Job description matching
- Resume tailoring
- Cover letter generation
- Interview preparation
- Multiple RAG knowledge bases
- Local embedding models
- PDF export for rewritten resumes
- Support for additional resume formats

---

## Deployment

The application is deployed using Streamlit Community Cloud.

Live Demo:

**Streamlit App:** <https://resume-reviewer-18.streamlit.app/>

---

# Summary

The project demonstrates the integration of several modern AI engineering concepts:

- Large Language Models
- Prompt Engineering
- Agentic Workflows
- Retrieval-Augmented Generation (RAG)
- Structured Outputs
- Semantic Search
- Parallel Agent Execution
- Web Search Integration

These components work together to produce grounded, modular, and personalized resume analysis.