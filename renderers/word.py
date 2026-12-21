from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor


def link(paragraph, line):
    run = paragraph.add_run(line.text)
    if line.url:
        anchor = OxmlElement("w:hyperlink")
        anchor.set(qn("r:id"), paragraph.part.relate_to(line.url, RT.HYPERLINK, is_external=True))
        run.underline = True
        anchor.append(run._r)
        paragraph._p.append(anchor)


def docx_bytes(style, header, contacts, sections):
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Inches(8.5), Inches(11)
    page.left_margin = page.right_margin = Inches(.7)
    page.top_margin = page.bottom_margin = Inches(.6)
    title_props = doc.styles["Title"].element.get_or_add_pPr()
    for border in title_props.findall(qn("w:pBdr")):
        title_props.remove(border)
    normal = doc.styles["Normal"]
    normal.font.name = style.font
    normal.font.size = Pt(style.size)
    normal.paragraph_format.space_after = Pt(2)
    normal.paragraph_format.line_spacing = 1.05

    def paragraph(kind="Normal", align="left"):
        p = doc.add_paragraph(style=kind)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if align == "center" else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(2)
        return p

    def heading(text, kind, align, size, space):
        p = paragraph(kind, align)
        p.paragraph_format.space_before = Pt(space)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.name = style.font
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor(0, 0, 0)
        return p

    heading(header["name"], "Title", style.align, 24, 0)
    if header.get("headline"):
        paragraph(align=style.align).add_run(header["headline"])
    p = paragraph(align=style.align)
    for index, contact in enumerate(contacts):
        if index:
            p.add_run(" | ")
        link(p, contact)
    for title, lines in sections:
        p = heading(title.upper(), "Heading 1", style.heading, 12, style.gap)
        if style.rule:
            border = OxmlElement("w:pBdr")
            edge = OxmlElement("w:bottom")
            edge.set(qn("w:val"), "single")
            edge.set(qn("w:sz"), "5")
            border.append(edge)
            p._p.get_or_add_pPr().append(border)
        for i, line in enumerate(lines):
            p = paragraph("List Bullet" if line.kind == "bullet" else "Normal")
            if line.kind == "entry":
                p.paragraph_format.space_before = Pt(4)
                p.paragraph_format.keep_with_next = i + 1 < len(lines) and lines[i+1].kind != "entry"
                p.add_run(line.text).bold = True
                if line.extra:
                    p.add_run(" | " + line.extra)
            elif line.kind == "skill":
                if line.text:
                    p.add_run(line.text + ": ").bold = True
                p.add_run(line.extra)
            elif line.kind == "sub":
                p.add_run(line.text).italic = True
            else:
                link(p, line)
    output = BytesIO()
    doc.save(output)
    return output.getvalue()
