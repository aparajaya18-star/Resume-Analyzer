def build_context(agent, context, info = ""):
    match agent:
        case "analysis":
            return {
                "resume_text": context["input"]["resume_text"],
                "candidate": context["parsed"]["candidate_profile"],
                "education": context["parsed"]["education"],
                "work_experience": context["parsed"]["work_experience"],
                "projects": context["parsed"]["identified_projects"],
                "skills": context["parsed"]["identified_skills"],
                "achievements": context["parsed"]["major_achievements"],
                "certifications": context["parsed"]["certifications"],
                "links": context["parsed"]["links"]
            }
        case "skill":
            return {
                "candidate": context["parsed"]["candidate_profile"],
                "education": context["parsed"]["education"],
                "work_experience": context["parsed"]["work_experience"],
                "projects": context["parsed"]["identified_projects"],
                "certifications": context["parsed"]["certifications"],
                "current_skills": context["parsed"]["identified_skills"],
                "analysis": context["analysis"]
            }
        case "project_planning":
            return {
                "candidate": context["parsed"]["candidate_profile"],
                "experience_level": context["analysis"]["experience_level"],
                "education": context["parsed"]["education"],
                "work_experience": context["parsed"]["work_experience"],
                "current_skills": context["parsed"]["identified_skills"],
                "target_skills": context["skills"]["recommended_skills"],
                "existing_projects": context["parsed"]["identified_projects"],
                "certifications": context["parsed"]["certifications"]
            }
        case "project_choose":
            return {
                "candidate": context["parsed"]["candidate_profile"],
                "experience_level": context["analysis"]["experience_level"],
                "education": context["parsed"]["education"],
                "work_experience": context["parsed"]["work_experience"],
                "current_skills": context["parsed"]["identified_skills"],
                "target_skills": context["skills"]["recommended_skills"],
                "existing_projects": context["parsed"]["identified_projects"],
                "search_results": info
            }
        case "rewrite":
            return {
                "original_resume": context["input"]["resume_text"],
                "candidate": context["parsed"]["candidate_profile"],
                "education": context["parsed"]["education"],
                "work_experience": context["parsed"]["work_experience"],
                "projects": context["parsed"]["identified_projects"],
                "skills": context["parsed"]["identified_skills"],
                "achievements": context["parsed"]["major_achievements"],
                "certifications": context["parsed"]["certifications"],
                "links": context["parsed"]["links"],
                "strengths": context["analysis"]["strengths"],
                "weaknesses": context["analysis"]["weaknesses"],
                "missing_sections": context['analysis']['missing_sections'],
                "formatting_issues": context['analysis']['formatting_issues'],
                "ats_issues": context["ats"]["issues"],
                "ats_improvements": context["ats"]["improvements"]
            }
