"""Each section couples its tag to the correct item schema."""
TEXT = {"type": "string"}


def array(item):
    return {"type": "array", "items": item}


def record(**fields):
    return {"type": "object", "properties": fields, "required": list(fields)}


STRINGS = array(TEXT)
ITEMS = {
    "education": record(institution=TEXT, degree=TEXT, location=TEXT, duration=TEXT, details=STRINGS),
    "experience": record(company=TEXT, role=TEXT, location=TEXT, duration=TEXT, bullets=STRINGS),
    "projects": record(name=TEXT, tech_stack=STRINGS, duration=TEXT, url=TEXT, bullets=STRINGS),
    "skills": record(category=TEXT, items=STRINGS),
    "publications": record(citation=TEXT, url=TEXT),
    "certifications": record(name=TEXT, issuer=TEXT, date=TEXT),
    "generic": record(heading=TEXT, description=TEXT, bullets=STRINGS),
    "paragraphs": TEXT,
    "bullets": TEXT,
}
SECTION = {
    "anyOf": [
        record(title={"type": "string", "minLength": 1},
               section_type={"type": "string", "enum": [kind]},
               content={**array(item), "minItems": 1})
        for kind, item in ITEMS.items()
    ]
}
