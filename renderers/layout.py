"""Shared reading order, typography and paragraph structure for all outputs."""
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Style:
    font: str
    size: float
    align: str
    heading: str
    rule: bool
    gap: int
    priority: tuple
    reference: str


STYLES = {
    "Engineering Classic": Style("Times New Roman", 11, "center", "left", True, 8,
        ("education", "experience", "projects", "skills"),
        "Jake’s Resume · compact project and experience layout"),
    "Academic Record": Style("Georgia", 11, "left", "left", True, 12,
        ("education", "publications", "experience", "projects"),
        "Harvard PhD resume examples · education and publications first"),
    "Business Professional": Style("Arial", 10.5, "center", "center", False, 11,
        ("experience", "education", "certifications", "skills"),
        "Harvard bullet point resume · experience first"),
}


def safe_link(raw):
    url = raw.strip()
    if url and "://" not in url and "." in url and ":" not in url:
        url = "https://" + url
    try:
        parts = urlsplit(url)
        if parts.scheme in ("https", "http") and parts.hostname and not any(c.isspace() for c in url):
            return url
    except ValueError:
        pass
    return ""


def join(*parts):
    return " | ".join(part for part in parts if part)


@dataclass
class Line:
    kind: str
    text: str
    extra: str = ""
    url: str = ""


def entry_lines(kind, item):
    if isinstance(item, str):
        yield Line("bullet" if kind == "bullets" else "text", item)
        return
    if kind in ("experience", "education"):
        yield Line("entry", item.get("company") or item.get("institution", ""), item.get("duration", ""))
        yield Line("sub", join(item.get("role") or item.get("degree"), item.get("location")))
    elif kind == "projects":
        yield Line("entry", item["name"], item.get("duration", ""))
        yield Line("sub", ", ".join(item["tech_stack"]))
        yield Line("link", item.get("url", ""), url=safe_link(item.get("url", "")))
    elif kind == "skills":
        yield Line("skill", item["category"], ", ".join(item["items"]))
    elif kind == "publications":
        yield Line("text", item["citation"])
        yield Line("link", item["url"], url=safe_link(item["url"]))
    elif kind == "certifications":
        yield Line("entry", join(item["name"], item["issuer"]), item["date"])
    elif kind == "generic":
        yield Line("entry", item["heading"])
        yield Line("text", item["description"])
    for bullet in item.get("bullets", item.get("details", [])):
        yield Line("bullet", bullet)


def layout(resume, style):
    header = resume["header"]
    contacts = [Line("contact", value) for value in
                (header.get("location"), header.get("phone"), header.get("email")) if value]
    for link in header["links"]:
        if link["url"]:
            contacts.append(Line("contact", link["url"], url=safe_link(link["url"])))
    sections = []
    if resume.get("professional_summary"):
        sections.append(("Professional Summary", [Line("text", resume["professional_summary"])]))

    def rank(section):
        kind = section["section_type"]
        return style.priority.index(kind) if kind in style.priority else len(style.priority)

    for section in sorted(resume["sections"], key=rank):
        lines = [line for item in section["content"]
                 for line in entry_lines(section["section_type"], item)
                 if line.text or line.extra]
        if lines:
            sections.append((section["title"], lines))
    if not sections:
        raise ValueError("Empty resume")
    return dict(style=style, header=header, contacts=contacts, sections=sections)
