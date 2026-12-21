"""Check PDF extraction locally. Retrieved advice can explain but never score."""
import re

from rag.database import retrieve
from utils.agent_call import call_gemini, TEMPERATURES

# Detect long runs of detached letters, not e.g. a pair of initials.
SPACED = re.compile(r"(?<!\w)(?:[A-Za-z][ \t]+){5,}[A-Za-z](?!\w)")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
PHONE = re.compile(r"(?<!\d)\+?\d(?:[ ().-]*\d){8,14}(?!\d)")
BROKEN = re.compile(r"[\ufffd\x00]|\(cid:\d+\)")


def assess(text, metadata):
    """Return a local heuristic, never a vendor confidence or matching score."""
    checks = []

    def flag(topic, points, observation, fix):
        checks.append(dict(topic=topic, points=points, observation=observation, fix=fix))

    missing = metadata.get("image_pages_without_text", [])
    if missing:
        pages = ", ".join(map(str, missing))
        flag("text_layer", 4, f"Images but no body text extracted on pages {pages}.",
             "Check whether these pages contain important text. If so, export from the source or use OCR.")
    broken = len(BROKEN.findall(text))
    if broken:
        points = 4 if broken >= 5 else 1
        flag("encoding", points, f"Found {broken} unreadable character markers in extracted text.",
             "Copy the PDF into plain text and check for missing characters. Re-export if needed.")
    spaced = len(SPACED.findall(text))
    if spaced:
        flag("fragmentation", 2, f"Found {spaced} sequences of individually spaced letters.",
             "Check headings and names for manual spaces between letters.")
    parallel = metadata.get("parallel_pages", [])
    if parallel:
        pages = ", ".join(map(str, parallel))
        flag("columns", 0, f"Side-by-side text blocks on pages {pages}.",
             "Check the extracted reading order before changing the layout.")
    if not EMAIL.search(text) and not PHONE.search(text):
        flag("contact", 0, "No recognizable email address or phone number in the text.",
             "Check whether your preferred contact information survives copying to plain text.")

    # With very little evidence a high score would be especially misleading.
    if sum(char.isalnum() for char in text) < 100:
        flag("text_layer", 0, "Too little text to estimate readability reliably.",
             "Compare the extracted text with the visible PDF before relying on the result.")
        return None, checks
    return max(1, 10 - sum(c["points"] for c in checks)), checks


PROMPT = """
Explain the supplied PDF extraction observations with practical next steps.
Use only the cited guidance assigned to each observation. Give one brief,
specific verification or repair step per observation, keyed by its ID.
Never introduce other issues, speculate about a layout, recommend unrelated
sections, assess keywords, invent qualifications or predict hiring outcomes.
Do not give a score. An observation can be a false positive. Phrase advice
conditionally and keep the original facts. Return JSON only.
"""


def ats_rag_agent(context):
    source = context["input"]
    score, checks = assess(source["resume_text"], source["metadata"])
    topics = [c["topic"] for c in checks] + ["layout", "confidence", "keywords", "fields", "skills"]
    documents = retrieve(topics, k=len(set(topics)))
    if not documents:
        raise RuntimeError("ATS knowledge unavailable")

    for check in checks:
        doc = next(d for d in documents if check["topic"] in d["concepts"].split(", "))
        check["reference"] = doc["id"]

    improvements = []
    if checks:
        observations = {f"check_{i}": check for i, check in enumerate(checks)}
        schema = {
            "type": "object", "required": list(observations),
            "properties": {key: {"type": "string", "minLength": 1, "maxLength": 300}
                           for key in observations},
        }
        guidance = {d["id"]: d["content"] for d in documents
                    if any(c["reference"] == d["id"] for c in checks)}
        response = call_gemini({"observations": observations, "guidance": guidance},
                               PROMPT, schema, temp=TEMPERATURES["ats"], retries=3)
        improvements = [response[key] for key in observations]
    return {
        "ats_score": score, "checks": checks, "retrieved_context": documents,
        "analysis": ("Review the extraction checks below." if checks else
                     "No image-only pages, unreadable character markers or widely spaced words detected."),
        "issues": [c["observation"] for c in checks],
        "improvements": improvements,
    }
