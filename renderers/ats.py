"""Streamlit presentation of ATS evidence, deductions and parsing checks."""
import streamlit as st

from agents.ats_score import CRITERIA

LABELS = {"pass": "Pass", "minor": "Minor concern", "partial": "Partial",
          "major": "Major concern", "fail": "Not readable", "na": "Not assessed", "review": "No deduction"}


def show_ats(ats, source):
    score = ats["ats_score"]
    st.metric("ATS compatibility estimate", "Insufficient evidence" if score is None else f"{score} / 100")
    st.caption("An estimate of readability and field recognition. Job fit and hiring outcomes are outside this score.")
    for row in ats.get("categories", []):
        name, bar, credit = st.columns([4, 4, 3], vertical_alignment="center")
        name.write(row["label"])
        if not row["weight"]:
            credit.caption("Excluded")
        else:
            bar.progress(row["points"] / row["weight"])
            credit.write(f'{row["points"]:g} / {row["weight"]}')
    st.caption("Independent checks count separately. Repeated findings affect the same check only once. "
               "The total is scaled to 100 using the applicable points.")
    with st.expander("How the points were calculated"):
        st.caption("Pass 100% · Minor 85% · Partial 60% · Major 25% · Fail 0%. Review notes carry no deduction.")
        lines = ["| Check | Result | Credit |", "| --- | --- | ---: |"]
        for row in ats.get("categories", []):
            for check in row["criteria"]:
                credit = f'{check["points"]:g} / {check["weight"]}' if check["status"] != "na" else "Excluded"
                lines.append(f'| {check["label"]} | {LABELS[check["status"]]} | {credit} |')
        st.markdown("\n".join(lines))
    if ats.get("strengths"):
        st.subheader("What’s working well")
        for strength in ats["strengths"]:
            st.text(f"✓ {strength}")

    docs = {doc["id"]: doc for doc in ats.get("retrieved_context", [])}
    for review, title in ((False, "What affected your score"), (True, "Additional checks and suggestions")):
        findings = [f for f in ats.get("checks", []) if (f["status"] == "review") == review]
        if not findings:
            continue
        st.subheader(title)
        for item in findings:
            with st.container(border=True):
                st.caption(f'{CRITERIA[item["criterion"]][1]} · {LABELS[item["status"]]}')
                if item.get("quote"):
                    st.text(f'“{item["quote"]}”')
                if item["evidence"] not in ats.get("strengths", []):
                    st.text(item["evidence"])
                st.text(item["advice"])
                ref = docs[item["reference"]]
                st.markdown(f'[{ref["source"]} · {ref["section"]}]({ref["url"]})')

    with st.expander("Verify extracted information"):
        st.caption("Counts compare parsed values with the PDF text. A mismatch may reflect an abbreviation "
                   "or a parser error. These differences alone do not cost points.")
        for row in ats.get("verification", []):
            matched, review = row["matched"], row["review"]
            st.write(f'**{row["label"]}** · {len(matched)} of {len(matched)+len(review)} matched')
            if matched:
                st.text(" · ".join(matched))
            if review:
                st.text("Check against original — " + " · ".join(review))
        for entry in ats.get("omissions", []):
            st.text(f'Possible missed {entry["field"]} — {entry["quote"]}')
        st.markdown("**Extracted PDF text**")
        st.text(source.get("resume_text", ""))
    with st.expander("Sources and parsing guidance"):
        for doc in docs.values():
            st.markdown(f'**[{doc["title"]}]({doc["url"]})**')
            st.caption(f'{doc["source"]} · {doc["date"]} · {doc["format"]} · {doc["license"]}')
            st.write(doc["section"])
            st.text(doc["content"])
