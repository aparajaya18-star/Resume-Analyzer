"""Evidence and credit rules shared by the ATS evaluator and the dashboard."""
import re
import unicodedata

CATEGORIES = {
    "text": ("Machine readability", 20, "text_layer"),
    "layout": ("Layout and formatting", 15, "typography"),
    "sections": ("Section organization", 15, "organization"),
    "fields": ("Information extractability", 20, "fields"),
    "dates": ("Dates and chronology", 10, "dates"),
    "skills": ("Skill text readability", 15, "skills"),
    "contact": ("Contact accessibility", 5, "contact"),
}
# Weights are fixed before evaluation. A weakness affects only its own check.
CRITERIA = {
    "coverage": ("text", "Text layer coverage", 12),
    "encoding": ("text", "Character integrity", 5),
    "fragmentation": ("text", "Word integrity", 3),
    "typography": ("layout", "Body text size", 5),
    "reading_order": ("layout", "Reading order", 10),
    "labels": ("sections", "Recognizable labels", 6),
    "boundaries": ("sections", "Section boundaries", 9),
    "identity": ("fields", "Distinct field values", 10),
    "pairing": ("fields", "Entry associations", 10),
    "validity": ("dates", "Usable date values", 5),
    "format": ("dates", "Consistent date notation", 2),
    "association": ("dates", "Dates linked to entries", 3),
    "separation": ("skills", "Term separation", 9),
    "spelling": ("skills", "Preserved characters and symbols", 6),
    "reachability": ("contact", "Readable contact method", 4),
    "links": ("contact", "Provided link text", 1),
}
CREDIT = {"pass": 100, "minor": 85, "partial": 60, "major": 25, "fail": 0}

SPACED = re.compile(r"(?<!\w)(?:[A-Za-z][ \t]+){5,}[A-Za-z](?!\w)")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
PHONE = re.compile(r"(?<!\d)\+?\d(?:[ ().-]*\d){8,14}(?!\d)")
BROKEN = re.compile(r"[\ufffd\x00]|\(cid:\d+\)")
PLACEHOLDER = re.compile(r"\b(?:19|20)xx\b", re.I)


def normalize(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(value.translate(str.maketrans("–—’", "--'")).split())


def verification(text, parsed):
    """Literal verification is a lower bound. Normalized or omitted fields need review."""
    raw = normalize(text)
    jobs = parsed.get("work_experience", [])
    schools = parsed.get("education", [])
    groups = {
        "Contact": list(parsed.get("contact", {}).values()),
        "Employers": [r["company"] for r in jobs],
        "Job titles": [r["role"] for r in jobs],
        "Employment dates": [r["duration"] for r in jobs],
        "Institutions": [r["institution"] for r in schools],
        "Education dates": [r.get("year") for r in schools],
        "Degrees": [r["degree"] for r in schools],
        "Skills": parsed.get("identified_skills", []),
        "Certifications": parsed.get("certifications", []),
        "Projects": [r.get("name") for r in parsed.get("identified_projects", [])],
        "Headings": parsed.get("section_headings", []),
    }
    rows = []
    for label, values in groups.items():
        values = list(dict.fromkeys(v.strip() for v in values if v and v.strip()))
        matches, review = [], []
        for value in values:
            pattern = r"(?<!\w)" + re.escape(normalize(value)) + r"(?!\w)"
            (matches if re.search(pattern, raw) else review).append(value)
        if values:
            rows.append(dict(label=label, matched=matches, review=review))
    return rows


def local_checks(text, meta, parsed):
    findings = []

    def flag(criterion, status, evidence, advice, topic=None):
        category = CRITERIA[criterion][0]
        findings.append(dict(criterion=criterion, category=category, status=status, evidence=evidence,
                             advice=advice, topic=topic or CATEGORIES[category][2]))

    missing = meta.get("image_pages_without_text", [])
    if missing:
        flag("coverage", "major" if len(missing) >= meta.get("page_count", 2) / 2 else "partial", f"Pages with images but no body text: {missing}.",
             "If these pages contain text, re-export or run OCR and verify the result.")
    broken = len(BROKEN.findall(text))
    if broken:
        severity = "fail" if broken > len(text) * .1 else "partial" if broken >= 5 else "minor"
        flag("encoding", severity, f"Found {broken} unreadable character markers.",
             "Check the copied text for missing characters and re-export with embedded fonts.", "encoding")
    if SPACED.search(text):
        flag("fragmentation", "minor", f"Separated letters: {SPACED.search(text).group()[:70]}",
             "Remove manual spaces between letters and check the copied heading.", "fragmentation")
    if meta.get("interruptions"):
        page, heading, other = meta["interruptions"][0]
        flag("reading_order", "minor",
             f"On page {page}, {heading} is followed by {other} from the other column before its own entries.",
             f"Move {other} into the main text flow so the copied {heading} heading stays with its entries.", "columns")
    elif meta.get("parallel_pages"):
        flag("reading_order", "review", f"Parallel text blocks on pages {meta['parallel_pages']}.",
             "Check that the extracted lines follow the intended column order.", "columns")
    if meta.get("overlap_pages"):
        flag("reading_order", "review", f"Overlapping text boxes on pages {meta['overlap_pages']}.",
             "Look for words obscured by adjacent lines or duplicate layers.")
    if meta.get("small_text_pct", 0) >= 25:
        flag("typography", "minor", f"{meta['small_text_pct']}% of text is smaller than 9 pt.",
             "Try larger body type and trim repetition to make space.")
    elif meta.get("dominant_size") and meta["dominant_size"] < 10:
        words = meta.get("peak_words", 0)
        flag("typography", "review", f"Most common type size is {meta['dominant_size']:g} pt"
             + (f", with up to {words} words per page." if words else "."),
             "Try 10 pt body text and shorten long bullets to give entries more space."
             if words >= 400 else "Check the smallest lines at actual size and enlarge them if hard to read.")
    if PLACEHOLDER.search(text):
        flag("validity", "partial", f"Unresolved year: {PLACEHOLDER.search(text).group()}.",
             "Replace template years with verified dates before submitting.")
    # A malformed range may have been skipped entirely by the parser.
    ranges = re.finditer(r"\b((?:19|20)\d{2})[ \t]*[-–—][ \t]*((?:19|20)\d{2})\b", text)
    for match in ranges:
        if match[1] > match[2]:
            flag("validity", "partial", f"End year precedes start year: {match[0]}.",
                 "Check the order of the dates against your records.")
    # Compare like-for-like dates only within work experience.
    durations = [j["duration"] for j in parsed.get("work_experience", [])
                 if j["duration"] and normalize(j["duration"]) in normalize(text)]
    numeric = next((d for d in durations if re.search(r"\b\d{1,2}/\d{4}", d)), None)
    named = next((d for d in durations if re.search(
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? +\d{4}", d, re.I)), None)
    if numeric and named:
        flag("format", "minor", f"Work dates use both {numeric} and {named}.",
             "Use one month and year format for comparable positions.")
    if (re.search(r"\bLinkedIn Link\b", text, re.I) and "linkedin.com/" not in text.lower()
            and meta.get("linkedin_link") is False):
        flag("links", "minor", "‘LinkedIn Link’ has no visible profile URL or LinkedIn hyperlink.",
             "Replace the placeholder with a readable profile URL or remove it.")
    contact = parsed.get("contact", {})
    phone = contact.get("phone", "")
    # Profile IDs and URL paths can resemble phone numbers.
    visible = re.sub(r"(?i)linkedin\.com/\S+[-/]\s*\n\S+", " ", text)
    visible = re.sub(r"(?i)(?:https?://|www\.|linkedin\.com/|github\.com/)\S+", " ", visible)
    if re.search(r"linkedin\.com/\S+[-/]\s*\n\S+", text, re.I):
        flag("links", "review", "The LinkedIn address wraps across lines in extracted text.",
             "Keep the profile URL on one line and test the copied address.")
    if not EMAIL.search(visible) and not PHONE.search(visible):
        flag("reachability", "review" if phone and phone in visible else "partial",
             "No standard email address or full phone number detected.",
             "Include a readable email address or phone number if this PDF will be used for applications.")
    elif phone and phone in text and 0 < len(re.sub(r"\D", "", phone)) < 10:
        flag("reachability", "review", f"Short phone number: {phone}",
             "Verify the number and add an area or country code if needed.")
    if not contact.get("name") and parsed.get("contact"):
        flag("reachability", "review", "The parser did not return a candidate name.",
             "Check whether your name is visible as ordinary text near the top of the page.")
    return findings


def grade(findings, excluded, enough_text):
    """Apply the worst substantiated status once per independent criterion."""
    rows = []
    earned = possible = 0
    for key, (label, _, _) in CATEGORIES.items():
        details = []
        for criterion, (group, name, weight) in CRITERIA.items():
            if group != key:
                continue
            ratings = [f["status"] for f in findings
                       if f["criterion"] == criterion and f["status"] in CREDIT]
            default = "na" if criterion in excluded else "pass"
            status = min(ratings, key=CREDIT.get, default=default)
            points = weight * CREDIT.get(status, 0)
            if status != "na":
                earned += points
                possible += weight
            details.append(dict(key=criterion, label=name, weight=weight,
                                status=status, points=points / 100))
        applicable = [c for c in details if c["status"] != "na"]
        rows.append(dict(key=key, label=label, criteria=details,
                         weight=sum(c["weight"] for c in applicable),
                         points=round(sum(c["points"] for c in applicable), 2)))
    if not enough_text or possible < 50:
        return None, rows
    # A minor issue on a small criterion should not round to a perfect score.
    score = (earned * 10 + possible // 2) // possible
    return score // 10 if score % 10 == 0 else score / 10, rows
