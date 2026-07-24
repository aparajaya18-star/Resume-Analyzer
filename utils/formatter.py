def format_resume(resume):
    output = []

    header = resume.get("header", {})

    output.append(header.get("name", ""))

    if header.get("headline"):
        output.append(header["headline"])

    contact = " | ".join(filter(None, [
        header.get("location"),
        header.get("phone"),
        header.get("email")
    ]))

    output.append(contact)

    if header.get("links"):
        output.append(
            " | ".join(
                f"{l['label']}: {l['url']}"
                for l in header["links"]
            )
        )

    output.append("")
    output.append(resume.get("professional_summary", ""))
    output.append("")

    for section in resume.get("sections", []):

        output.append(section.get("title", ""))
        output.append("-" * len(section.get("title", "")))

        match section.get("section_type", ""):

            case "paragraphs":
                output.extend(section.get("content", []))

            case "bullets":
                for bullet in section.get("content", []):
                    output.append(f"• {bullet}")

            case "education":
                for edu in section.get("content", []):
                    output.append(edu.get("institution", ""))
                    output.append(edu.get("degree", ""))

                    if edu.get("duration"):
                        output.append(edu["duration"])

                    for detail in edu.get("details", []):
                        output.append(f"• {detail}")

                    output.append("")

            case "experience":
                for exp in section.get("content", []):
                    output.append(
                        f'{exp.get("role", "")} | {exp.get("company", "")}'
                    )

                    if exp.get("duration"):
                        output.append(exp["duration"])

                    for bullet in exp.get("bullets", []):
                        output.append(f"• {bullet}")

                    output.append("")

            case "projects":
                for project in section.get("content", []):
                    output.append(project.get("name", ""))

                    if project.get("tech_stack"):
                        output.append("Tech: " + ", ".join(project["tech_stack"]))

                    for bullet in project.get("bullets", []):
                        output.append(f"• {bullet}")

                    output.append("")

            case "skills":
                for group in section.get("content", []):
                    output.append(
                        f'{group.get("category", "")}: '
                        + ", ".join(group.get("items", []))
                    )

        output.append("")

    return "\n".join(output)