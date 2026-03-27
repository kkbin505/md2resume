import os
import re
import argparse
import markdown
from openai import OpenAI
from dotenv import load_dotenv
from weasyprint import HTML, CSS
import sys
import qrcode
import base64
import json
from io import BytesIO
import ast

class KeywordRegularizer:
    """
    Module for semantic regularization of keywords based on an ontology.
    It maps various technical terms to their canonical base forms.
    """
    
    def __init__(self, ontology_path='Keyword.json'):
        self.ontology_path = ontology_path
        self.ontology = self._load_ontology()
        self.synonym_map = self._build_synonym_map()

    def _load_ontology(self):
        """Loads the ontology from the specified JSON/Python file."""
        if not os.path.exists(self.ontology_path):
            # Attempt to find it in the same directory as the script
            script_dir = os.path.dirname(os.path.abspath(__file__))
            alt_path = os.path.join(script_dir, self.ontology_path)
            if os.path.exists(alt_path):
                self.ontology_path = alt_path
            else:
                return {}
            
        try:
            with open(self.ontology_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Clean up the content to extract the dictionary
            content = re.sub(r'^\s*ATS_ONTOLOGY\s*=\s*', '', content)
            content = content.strip().rstrip(';')
            
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                return ast.literal_eval(content)
        except Exception as e:
            return {}

    def _build_synonym_map(self):
        """Builds a flat mapping from keywords to canonical keys."""
        mapping = {}
        
        def process_category(data, parent_key=""):
            if isinstance(data, dict):
                if "base" in data and "expand" in data:
                    canonical_name = parent_key.lower()
                    for word in data.get("base", []):
                        mapping[self._normalize(word)] = canonical_name
                    for word in data.get("expand", []):
                        mapping[self._normalize(word)] = canonical_name
                else:
                    for key, value in data.items():
                        process_category(value, key)
        
        process_category(self.ontology)
        return mapping

    def _normalize(self, text):
        """Standard normalization for keyword matching."""
        if not text:
            return ""
        text = text.lower().strip()
        text = re.sub(r"[-_/]", " ", text)
        text = re.sub(r"[^a-z0-9\s]", "", text)
        text = re.sub(r"\s+", " ", text)
        return text

    def regularize(self, keyword):
        """Maps a given keyword to its canonical form."""
        normalized = self._normalize(keyword)
        return self.synonym_map.get(normalized, normalized)

    def is_match(self, kw1, kw2):
        """Checks if two keywords are semantically equivalent."""
        reg1 = self.regularize(kw1)
        reg2 = self.regularize(kw2)
        if reg1 == reg2:
            return True
        norm1 = self._normalize(kw1)
        norm2 = self._normalize(kw2)
        if norm1 and norm2:
            if norm1 in norm2 or norm2 in norm1:
                return True
        return False

    def regularize_list(self, keywords):
        """Regularizes a list of keywords and deduplicates."""
        if not keywords:
            return []
        regularized = [self.regularize(kw) for kw in keywords]
        seen = set()
        result = []
        for item in regularized:
            if item not in seen:
                result.append(item)
                seen.add(item)
        return result

# Singleton instance
regularizer = KeywordRegularizer()


# Load environment variables
load_dotenv()

def pick_model(task_type):
    if task_type == "extraction":
        return "gpt-4o-mini"
    elif task_type == "rewrite":
        return "gpt-4.1-mini"
    elif task_type == "ats":
        return "gpt-4o-mini"
    elif task_type == "audit":
        return "gpt-4.1-mini"
    else:
        return "gpt-4o-mini"

def fix_markdown_list_spacing(text):
    """
    Ensure list symbols (*) have a blank line before them, 
    otherwise PDF engine might not render them as dots.
    """
    lines = text.split('\n')
    fixed_lines = []
    for i in range(len(lines)):
        current_line = lines[i]
        # If line is a list item (* or -)
        if re.match(r'^\s*[\*\-]\s+', current_line):
            # If previous line exists, is not empty, and is not a header
            if i > 0 and fixed_lines[-1].strip() != "" and not fixed_lines[-1].startswith('#'):
                fixed_lines.append("")
        fixed_lines.append(current_line)
    return '\n'.join(fixed_lines)

def post_process_highlighting(text, jd_signals):
    """
    Automatically bold JD keywords in the final resume.
    """
    if not jd_signals:
        return text

    keywords_to_bold = set()
    # Collect keywords from all relevant JD fields
    for field in ["must_have_keywords", "nice_to_have_keywords", "tools", "focus_areas"]:
        if field in jd_signals:
            keywords_to_bold.update(jd_signals.get(field, []))

    processed_text = text
    # Sort by length descending to avoid partial matching overlapping longer terms
    for kw in sorted(keywords_to_bold, key=len, reverse=True):
        if not kw or len(kw) < 2:
            continue
        
        # Match word boundaries, making sure it's not already bolded
        pattern = re.compile(rf'(?<!\*\*)\b({re.escape(kw)})\b(?!\*\*)', re.IGNORECASE)
        processed_text = pattern.sub(r'**\1**', processed_text)
        
    return processed_text

def tailor_resume(master_resume_path, job_description_path, output_md_path, focus_section=None, user_thoughts=None, jd_signals=None, optimization_data=None):
    print(f"Reading {master_resume_path} and {job_description_path}...")
    
    # Use optimized text if available, otherwise read from path
    if optimization_data and "optimized_resume" in optimization_data:
        master_resume = optimization_data["optimized_resume"]
    else:
        with open(master_resume_path, 'r', encoding='utf-8') as f:
            master_resume = f.read()
        
    with open(job_description_path, 'r', encoding='utf-8') as f:
        job_description = f.read()

    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )

    model = os.getenv("MODEL_NAME", pick_model("rewrite"))

    system_message = (
        "You are an UCI mechanical engineering Career Coach and Resume Strategist. "
        "Your expertise lies in translating veteran engineering experience into high-impact, "
        "concise narratives that match specific JD requirements perfectly without losing the 'soul' of the original experience."
        "Act as a Curator, not just an Editor. Prioritize 'Active High-Impact' experiences (like G0 Licensing or BEV3 development) over legacy maintenance tasks. If an experience doesn't directly solve a pain point in the target JD, suggest moving it to a secondary 'Technical Expertise' block."    
    )

    # Load user specific profile/guidance from input/config.json if it exists
    user_info = "Role: Professional Technical Candidate."
    config_path = os.path.join(os.path.dirname(master_resume_path), 'config.json')
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                user_info = f"Candidate Profile: {config.get('candidate_profile', '')}\n\nStrategic Guidance: {config.get('tailoring_guidance', '')}"
        except Exception as e:
            print(f"Warning: Could not read config.json: {e}")

    prompt = f"""
{user_info}

Task: Tailor the resume for ATS optimization.

CRITICAL RULES:

1. DO NOT rewrite or restructure sentences.
2. DO NOT replace verbs with stronger synonyms.
3. DO NOT introduce consulting-style language.
4. DO NOT change tone or narrative style.

---

ALLOWED ONLY:

1. Bold JD keywords when they already exist in text
2. Minor clarification without changing sentence structure
3. Split bullets ONLY if already multiple ideas exist

---

STRICT STYLE:

- Keep original engineering tone
- Keep original verbs (Led, Developed, Identified)
- Keep bullet structure unchanged
- One idea per bullet (only if already present)

---

ANTI-HALLUCINATION:

- NEVER introduce new tools, methods, or metrics
- ONLY use information explicitly present in resume

---

OUTPUT:

Return ONLY Markdown.
"""

    if focus_section and user_thoughts:
        prompt += f"\n\nUSER'S CUSTOM THOUGHTS for section '{focus_section}':\n> {user_thoughts}\n"
        prompt += f"Instruction: Seamlessly integrate the above thoughts into the '{focus_section}' section of the resume. Maintain the flow.\n"

    if jd_signals:
        prompt += f"\nTARGET ANALYSIS (Structured Signals):\n"
        prompt += f"- Role: {jd_signals.get('role_title', 'Unknown')}\n"
        prompt += f"- Seniority Target: {jd_signals.get('seniority', 'Unknown')}\n"
        prompt += f"- Critical Keywords to include/emphasize: {', '.join(jd_signals.get('must_have_keywords', []))}\n"
        prompt += f"- Primary Focus Areas: {', '.join(jd_signals.get('focus_areas', []))}\n"
        prompt += f"- Recommended Tools: {', '.join(jd_signals.get('tools', []))}\n"
        
        if optimization_data and "authorized_synonyms" in optimization_data:
            prompt += "\nAUTHORIZED SYNONYM SUBSTITUTIONS (Verified via Ontology):\n"
            prompt += "The following JD keywords are authorized for use because they are recognized as professional synonyms for experience found in the master resume. You can use these JD terms to improve ATS visibility while remaining factual:\n"
            for auth in optimization_data["authorized_synonyms"]:
                prompt += f"- {auth}\n"

        if optimization_data and "rewrite_suggestions" in optimization_data:
            # Only show rewrite suggestions if they aren't authorized synonyms
            suggestions = [s for s in optimization_data["rewrite_suggestions"] 
                          if not any(auth_syn in s for auth_syn in optimization_data.get("authorized_synonyms", []))]
            if suggestions:
                prompt += "\nNON-MANDATORY SKILL HINTS (Check for related experience):\n"
                prompt += "The following skills are in the JD but missing from the master resume. ONLY include them if they represent a legitimate synonym or if the user has provided specific 'thoughts' that justify their inclusion. DO NOT hallucinate tools the candidate has not used.\n"
                for suggestion in suggestions:
                    prompt += f"- [HINT] {suggestion}\n"
        
        prompt += "\nINSTRUCTION: Prioritize these signals. Ensure the 'must_have_keywords' are naturally integrated and bolded where applicable. If a keyword is NOT in the master resume, and NOT a synonym of existing experience, DO NOT add it.\n"

    prompt += f"\nJOB DESCRIPTION:\n{job_description}\n\nMASTER RESUME (MARKDOWN):\n{master_resume}\n"

    print(f"Calling OpenAI API ({model})...")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_message},
            {"role": "user", "content": prompt}
        ],
        temperature=0.7
    )

    tailored_resume = response.choices[0].message.content

    # Remove markdown code blocks if present
    tailored_resume = re.sub(r'^```(markdown|yaml)?\s*', '', tailored_resume, flags=re.MULTILINE)
    tailored_resume = re.sub(r'\s*```$', '', tailored_resume, flags=re.MULTILINE)
    
    # --- Post-processing ---
    print("Post-processing: Fixing list spacing and highlighting keywords...")
    tailored_resume = fix_markdown_list_spacing(tailored_resume)
    tailored_resume = post_process_highlighting(tailored_resume, jd_signals)

    with open(output_md_path, 'w', encoding='utf-8') as f:
        f.write(tailored_resume)
    
    print(f"Tailored resume saved to {output_md_path}")
    return tailored_resume

def generate_qr_code(url):
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=0,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    return f"data:image/png;base64,{img_str}"

def convert_to_pdf(md_content, output_pdf_path, css_path=None):
    print("Converting to PDF...")
    
    # Strip YAML header if present (common in Pandoc-style MD)
    import re
    cleaned_md = re.sub(r'^(yaml\s+)?---\s*.*?\s*---\s*', '', md_content, flags=re.DOTALL | re.MULTILINE)
    
    # Convert Markdown to HTML
    html_content = markdown.markdown(cleaned_md, extensions=['extra', 'smarty', 'sane_lists', 'nl2br'])
    
    # Get QR code URL
    qr_url = "https://your-portfolio.net"
    config_path = os.path.join('input', 'config.json')
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                qr_url = config.get('qr_url', qr_url)
        except:
            pass
    
    qr_code_base64 = generate_qr_code(qr_url)
    
    # Restore the previous tight A4 layout with centered header
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
        <style>
            @page {{
                margin: 0.4in 0.5in;
                size: A4;
            }}
            body {{
                font-family: 'Inter', -apple-system, sans-serif;
                font-size: 9.5pt;
                line-height: 1.4;
                color: #000;
                margin: 0;
                padding: 0;
                -webkit-font-smoothing: antialiased;
            }}
            h1 {{
                text-align: center;
                font-family: 'Inter', sans-serif;
                font-weight: 800;
                font-size: 22pt;
                margin: 0 0 -2px 0;
                color: #000 !important;
                letter-spacing: -1px;
            }}
            /* Specific Job Title / Subheading */
            body > p:first-of-type {{
                text-align: center;
                font-family: 'JetBrains Mono', monospace;
                font-weight: 500;
                font-size: 10pt;
                text-transform: uppercase;
                letter-spacing: 3px;
                margin: 0 0 2px 0;
                color: #444 !important;
            }}
            /* Contact Info Line */
            body > p:nth-of-type(2) {{
                text-align: center;
                font-family: 'Inter', sans-serif;
                font-size: 9pt;
                margin: 0 0 6px 0;
                color: #555 !important;
            }}
            h2 {{ 
                font-family: 'JetBrains Mono', monospace;
                font-weight: 700;
                font-size: 11pt;
                color: #000 !important; 
                border-bottom: 1.5px solid #000; 
                margin: 10px 0 4px 0;
                padding-bottom: 2px;
                text-transform: uppercase;
                letter-spacing: 1px;
                clear: both;
            }}
            h3 {{ 
                font-size: 10pt;
                font-weight: 600;
                margin: 6px 0 2px 0;
                color: #111; 
                display: flex;
                justify-content: space-between;
            }}
            p {{
                margin: 3px 0;
            }}
            a {{
                color: #000;
                text-decoration: underline;
            }}
            ul {{ 
                padding-left: 25px; 
                margin: 4px 0;
                list-style-position: outside;
            }}
            li {{ 
                margin-bottom: 1px; 
            }}
            strong, em, i, b, span, li {{ 
                color: #000 !important; 
            }}
            
            p, h1, h2, h3, div {{
                color: #000 !important;
            }}
            
            /* Tight Section Spacing Control */
            .section-break {{
                margin-top: 5px;
            }}
            
            /* QR Code Position */
            #qr-code {{
                position: absolute;
                top: 0;
                right: 0;
                width: 70px;
                height: 70px;
            }}
        </style>
    </head>
    <body style="color: #000 !important;">
        <img id="qr-code" src="{qr_code_base64}" alt="QR Code">
        {html_content}
    </body>
    </html>
    """
    
    stylesheets = []
    if css_path and os.path.exists(css_path):
        stylesheets.append(CSS(css_path))
    
    try:
        HTML(string=full_html).write_pdf(output_pdf_path, stylesheets=stylesheets)
        print(f"PDF generated: {output_pdf_path}")
        return True
    except PermissionError:
        print(f"Error: Could not write to {output_pdf_path}. Please close the PDF file if it is open and try again.")
        return False
    except Exception as e:
        print(f"Error generating PDF: {e}")
        return False

def extract_company_name(job_description):
    print("Extracting company name from JD...")
    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    model = os.getenv("MODEL_NAME", pick_model("extraction"))
    
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a helpful assistant. Extract only the company name from the job description. If not found, return 'Company'."},
            {"role": "user", "content": f"Extract the company name from this job description:\n\n{job_description}"}
        ],
        temperature=0
    )
    name = response.choices[0].message.content.strip()
    # Clean the name for filename usage
    import re
    name = re.sub(r'[\\/*?:"<>|]', "", name) # Remove illegal filename characters
    name = name.replace(" ", "_")
    return name

def extract_jd_signals(job_description):
    print("Extracting structured hiring signals from JD...")
    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    model = os.getenv("MODEL_NAME", pick_model("extraction"))
    
    system_prompt = """You are a strict information extraction system.

Your task is to extract structured information from a resume/job description and output ONLY valid JSON.

---

# HARD RULES (must follow)

1. Output must be valid JSON only. No explanations, no comments.

2. All list fields MUST:
   - contain UNIQUE values only
   - have NO duplicates under any circumstances
   - be treated as mathematical sets (NOT arrays)

3. Do NOT repeat the same concept in different forms.
   Example: "python", "Python", "python programming" → keep only "python"

4. Do NOT over-generate.
   Only include items explicitly supported or strongly implied by the text.

5. Normalize values:
   - lowercase all keywords/tools
   - remove extra spaces

6. If unsure, prefer omission over guessing.

---

# EXTRA CONSTRAINTS

1 tools field must be a deduplicated set of software/tools only
2 must_have_keywords must be job-critical skills only
3 nice_to_have_keywords must be optional or secondary skills
4 Do not include soft skills (e.g., communication, teamwork, innovation, documentation) in must_have_keywords or tools.
5 Only include technical skills, engineering methods, and domain knowledge.


---

# OUTPUT SCHEMA

Return JSON in this format:

{
  "role_title": string,
  "seniority": "junior" | "mid" | "senior" | "lead",
  "must_have_keywords": string[],
  "nice_to_have_keywords": string[],
  "tools": string[],
  "focus_areas": string[]
}

---


---

Return ONLY JSON."""

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"JOB DESCRIPTION:\n{job_description}"}
        ],
        temperature=0,
        response_format={"type": "json_object"}
    )
    
    try:
        signals = json.loads(response.choices[0].message.content)
        # Apply semantic regularization to all keyword lists
        for field in ["must_have_keywords", "nice_to_have_keywords", "tools", "focus_areas"]:
            if field in signals:
                signals[field] = regularizer.regularize_list(signals[field])
        return signals
    except Exception as e:
        print(f"Error parsing JSON from LLM: {e}")
        return {
            "role_title": "",
            "seniority": "unknown",
            "must_have_keywords": [],
            "nice_to_have_keywords": [],
            "tools": [],
            "focus_areas": []
        }




# ---------- 1. normalize ----------
def normalize(text):
    if not text:
        return ""
    text = text.lower().strip()
    text = re.sub(r"[-_/]", " ", text)
    text = re.sub(r"[^a-z0-9\s]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text

# ---------- 2. fuzzy match ----------
def is_match(jd_item, cv_item):
    # Try regularization matching first (using Keyword.json rules)
    if regularizer.is_match(jd_item, cv_item):
        return True

    jd_n = normalize(jd_item)
    cv_n = normalize(cv_item)

    if jd_n == cv_n:
        return True

    # partial match fallback
    if jd_n and cv_n:
        if jd_n in cv_n or cv_n in jd_n:
            return True

    return False


def match_sets(jd_list, cv_list):
    matched = []
    missing = []

    for jd_item in jd_list:
        if any(is_match(jd_item, cv_item) for cv_item in cv_list):
            matched.append(jd_item)
        else:
            missing.append(jd_item)

    return {
        "matched": matched,
        "missing": missing
    }


def coverage(matched, total):
    if not total:
        return 0
    return round(len(matched) / len(total) * 100, 2)

def match_ats(jd_signals, candidate_signals):
    print("Executing Rule-based ATS Matching Engine...")

    # ----------------------------
    # 0. GLOBAL CONTEXT (FLATTEN)
    # ----------------------------
    # Combine all candidate fields into a single list for global searching
    global_cv_list = (
        candidate_signals.get("must_have_keywords", []) +
        candidate_signals.get("tools", []) +
        candidate_signals.get("focus_areas", []) +
        candidate_signals.get("nice_to_have_keywords", [])
    )

    jd_must = jd_signals.get("must_have_keywords", [])
    jd_tools = jd_signals.get("tools", [])
    jd_nice = jd_signals.get("nice_to_have_keywords", [])

    # ----------------------------
    # 1. SET MATCHING (GLOBAL LOOKUP)
    # ----------------------------
    must = match_sets(jd_must, global_cv_list)
    tools = match_sets(jd_tools, global_cv_list)
    nice = match_sets(jd_nice, global_cv_list)

    # ----------------------------
    # 2. NORMALIZED SCORE (SAFE)
    # ----------------------------
    def safe_cov(matched, total):
        total_len = len(total)
        if total_len == 0:
            return 0.0
        return len(matched) / total_len

    must_score = safe_cov(must["matched"], jd_must)
    tool_score = safe_cov(tools["matched"], jd_tools)
    nice_score = safe_cov(nice["matched"], jd_nice)

    # ----------------------------
    # 3. WEIGHTED SCORE (CLAMPED)
    # ----------------------------
    raw_score = (
        must_score * 0.7 +
        tool_score * 0.2 +
        nice_score * 0.1
    )

    overall_score = round(max(0, min(raw_score * 100, 100)), 2)

    # ----------------------------
    # 4. MATCH LEVEL (FIXED THRESHOLD)
    # ----------------------------
    if overall_score >= 85:
        match_level = "excellent"
    elif overall_score >= 70:
        match_level = "high"
    elif overall_score >= 40:
        match_level = "medium"
    else:
        match_level = "low"

    # ----------------------------
    # 5. RECOMMENDATION (DETERMINISTIC)
    # ----------------------------
    if must_score < 0.5:
        recommendation = "reject"
    elif overall_score >= 70:
        recommendation = "strong_hire"
    elif overall_score >= 40:
        recommendation = "consider"
    else:
        recommendation = "reject"

    # ----------------------------
    # 6. GAP ANALYSIS (PURE RULES, NO LLM)
    # ----------------------------
    gap_analysis = []

    if must["missing"]:
        gap_analysis.append(
            f"Missing critical skills: {', '.join(list(must['missing'])[:3])}"
        )
    else:
        gap_analysis.append("All critical must-have skills are covered.")

    if tools["missing"]:
        gap_analysis.append(
            f"Missing tools: {', '.join(list(tools['missing'])[:3])}"
        )
    else:
        gap_analysis.append("All required tools are covered.")

    # ----------------------------
    # 7. FINAL OUTPUT
    # ----------------------------
    return {
        "match_score": overall_score,
        "match_level": match_level,
        "matched_must_have": list(must["matched"]),
        "missing_must_have": list(must["missing"]),
        "matched_nice_to_have": list(nice["matched"]),
        "matched_tools": list(tools["matched"]),
        "missing_tools": list(tools["missing"]),
        "strength_summary": [
            f"Matched {len(must['matched'])} critical skills",
            f"Matched {len(tools['matched'])} technical tools",
            f"Nice-to-have coverage: {len(nice['matched'])}"
        ],
        "gap_analysis": gap_analysis,
        "recommendation": recommendation,
        "must_score": round(must_score, 3),
        "tools_score": round(tool_score, 3),
        "nice_score": round(nice_score, 3)
    }

def optimize_resume(jd_signals, candidate_signals, raw_resume_text):
    print("Running Resume Optimization Engine...")

    must = match_sets(
        jd_signals.get("must_have_keywords", []),
        candidate_signals.get("must_have_keywords", [])
    )

    tools = match_sets(
        jd_signals.get("tools", []),
        candidate_signals.get("tools", [])
    )

    # ---- GAP分析 ----
    missing_skills = must["missing"] + tools["missing"]

    # ---- rewrite suggestions ----
    suggestions = []
    for skill in missing_skills[:8]:
        # Provide as a hint for the user/LLM to consider if there is related experience
        suggestions.append(f"Consider identifying if you have overlap with: {skill}")

    # ---- NO MORE AUTOMATIC INJECTION (Anti-Hallucination) ----
    # We return the original text used as input, ensuring no 'faked' lines are added.
    optimized_resume = raw_resume_text

    # ---- Synonym Authorization ----
    authorized_synonyms = []
    jd_all = set(jd_signals.get("must_have_keywords", []) + jd_signals.get("tools", []))
    cv_all = set(candidate_signals.get("must_have_keywords", []) + candidate_signals.get("tools", []) + 
                 candidate_signals.get("focus_areas", []) + candidate_signals.get("nice_to_have_keywords", []))
    
    for jk in jd_all:
        is_direct = any(jk.lower().strip() == ck.lower().strip() for ck in cv_all)
        if not is_direct:
            for ck in cv_all:
                if regularizer.is_match(jk, ck):
                    # Identified a bridge
                    authorized_synonyms.append(f"JD keyword '{jk}' is authorized as it relates to '{ck}' from your resume.")
                    break # One bridge is enough for authorization

    return {
        "missing_skills": missing_skills,
        "rewrite_suggestions": suggestions,
        "authorized_synonyms": authorized_synonyms,
        "optimized_resume": optimized_resume
    }

def audit_resume(master_resume_text, tailored_resume_text, authorized_synonyms=None):
    print("Running Final Resume Audit Layer...")
    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    
    model = os.getenv("MODEL_NAME", pick_model("audit"))
    
    prompt = f"""
You are a Resume Auditor.

Your job is to verify that the generated resume is factually consistent with the master resume, focusing on preventing hard skill hallucinations.

INPUTS:
- MASTER RESUME:
{master_resume_text}

- GENERATED RESUME:
{tailored_resume_text}

TASK:

1. Hard Skill Hallucination Check (CRITICAL):
Identify any SPECIFIC tools, software, or technical protocols that appear in the generated resume but are NOT in the master resume.

2. Metrics & Claims Check (WARNING):
Flag any metrics or impact claims that seem exaggerated or unsupported by the master resume.

3. Readability Check (WARNING):
Flag long sentences (>25 words) or keyword stuffing.

4. Synonym Awareness (IMPORTANT):
The following terms have been verified as synonyms for existing experience. Do NOT flag them as hallucinations:
{", ".join(authorized_synonyms) if authorized_synonyms else "None."}

5. Output in JSON:

{{
  "hard_skill_hallucinations": [...],
  "warnings": {{
    "suspicious_metrics": [...],
    "readability_issues": [...]
  }},
  "final_verdict": "pass" | "pass_with_warnings" | "fail"
}}

VERDICT RULES:
- "fail": If there are any "hard_skill_hallucinations" (new tools/software added).
- "pass_with_warnings": If there are no hard hallucinations but there are suspicious metrics or readability issues.
- "pass": If everything is clean.

STRICT RULES:
- Output ONLY valid JSON.
- Do NOT rewrite the resume.
- Only audit.
"""

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a strict technical resume auditor. Output JSON only."},
                {"role": "user", "content": prompt}
            ],
            response_format={ "type": "json_object" }
        )
        
        audit_result = json.loads(response.choices[0].message.content)
        return audit_result
    except Exception as e:
        print(f"Error during audit: {e}")
        return {
            "hallucinations": [],
            "suspicious_metrics": [],
            "readability_issues": [f"Audit failed: {str(e)}"],
            "final_verdict": "fail"
        }

def main():
    parser = argparse.ArgumentParser(description="Tailor resume and generate PDF.")
    parser.add_argument("file", nargs="?", help="Existing markdown file for direct PDF conversion.")
    parser.add_argument("-i", "--interactive", action="store_true", help="Run in interactive mode to focus on specific sections.")
    parser.add_argument("-r", "--resume", help="Path to the master resume file.")
    parser.add_argument("-j", "--jd", help="Path to the job description file.")
    args = parser.parse_args()

    # If a markdown file is provided as an argument, directly convert it to PDF
    if args.file and args.file.endswith('.md'):
        file_path = args.file
        if os.path.exists(file_path):
            print(f"Direct conversion mode: {file_path}")
            pdf_path = file_path.replace('.md', '.pdf')
            with open(file_path, 'r', encoding='utf-8') as f:
                md_content = f.read()
            # Convert to PDF
            success = convert_to_pdf(md_content, pdf_path)
            if not success:
                print("❌ PDF Error: File locked. Close the PDF and try again.")
                sys.exit(1)
            sys.exit(0)

    # Define paths for normal mode
    input_dir = 'input'
    output_dir = 'output'
    
    # Priority: Command line argument > Default file name > Fallback/First file
    master_resume_path = args.resume if args.resume else os.path.join(input_dir, 'master_resume.md')
    job_description_path = args.jd if args.jd else os.path.join(input_dir, 'job_description.txt')
    
    # Resolve Master Resume Path
    if not os.path.exists(master_resume_path):
        md_files = sorted([f for f in os.listdir(input_dir) if f.endswith('.md') and f != 'master_resume.md'])
        if md_files:
            master_resume_path = os.path.join(input_dir, md_files[0])
            print(f"Using {master_resume_path} as master resume.")
        else:
            print(f"Error: No resume file found in {input_dir}")
            sys.exit(1)
    else:
        print(f"Using resume: {master_resume_path}")

    # Resolve Job Description Path
    if not os.path.exists(job_description_path):
        txt_files = sorted([f for f in os.listdir(input_dir) if f.endswith('.txt') and f != 'job_description.txt'])
        if txt_files:
            job_description_path = os.path.join(input_dir, txt_files[0])
            print(f"Using {job_description_path} as job description.")
        else:
            print(f"Error: No job description file found in {input_dir}")
            sys.exit(1)
    else:
        print(f"Using JD: {job_description_path}")

    focus_section = None
    user_thoughts = None

    if args.interactive:
        print("\n--- Interactive Mode ---")
        if not os.path.exists(master_resume_path):
            print(f"Error: {master_resume_path} not found.")
            sys.exit(1)
            
        with open(master_resume_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Simple regex to find sections (lines starting with ##)
        sections = re.findall(r'^##\s+(.*)', content, re.MULTILINE)
        if sections:
            print("Detected sections:")
            for i, sec in enumerate(sections, 1):
                print(f"[{i}] {sec}")
            
            choice = input("\nEnter section number to focus on (or Enter to skip): ").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(sections):
                focus_section = sections[int(choice)-1]
                user_thoughts = input(f"Enter your thoughts for '{focus_section}': ").strip()
        else:
            print("No ## sections detected. Using full resume tailoring.")
            user_thoughts = input("Enter your specific thoughts/instructions: ").strip()
            focus_section = "General"

    if not os.path.exists(master_resume_path):
        print(f"Error: {master_resume_path} not found.")
        sys.exit(1)
    if not os.path.exists(job_description_path):
        print(f"Error: {job_description_path} not found.")
        sys.exit(1)

    # Read JD once for company extraction
    with open(job_description_path, 'r', encoding='utf-8') as f:
        jd_content = f.read()
    
    company_name = extract_company_name(jd_content)
    print(f"Detected Company: {company_name}")

    output_md_path = os.path.join(output_dir, f'resume_{company_name}.md')
    output_pdf_path = os.path.join(output_dir, f'resume_{company_name}.pdf')

    # Ensure output directory exists
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # Extract signals and save to JSON
    jd_signals = extract_jd_signals(jd_content)
    signals_path = os.path.join(output_dir, f'jd_signals_{company_name}.json')
    with open(signals_path, 'w', encoding='utf-8') as f:
        json.dump(jd_signals, f, indent=2, ensure_ascii=False)
    print(f"JD signals saved to {signals_path}")

    # ATS Match Engine
    print("\n--- ATS Match Engine ---")
    with open(master_resume_path, 'r', encoding='utf-8') as f:
        master_resume_content = f.read()
    
    print("Analyzing candidate profile from master resume...")
    candidate_signals = extract_jd_signals(master_resume_content)
    
    ats_result = match_ats(jd_signals, candidate_signals)
    ats_result_path = os.path.join(output_dir, f'ats_match_{company_name}.json')
    with open(ats_result_path, 'w', encoding='utf-8') as f:
        json.dump(ats_result, f, indent=2, ensure_ascii=False)
    
    print(f"ATS Match Score: {ats_result.get('match_score')}/100 ({ats_result.get('match_level')})")
    print(f"Recommendation: {ats_result.get('recommendation')}")
    print(f"ATS match report saved to {ats_result_path}")

    # Resume Optimization Engine
    optimization_data = optimize_resume(jd_signals, candidate_signals, master_resume_content)

    try:
        tailored_content = tailor_resume(master_resume_path, job_description_path, output_md_path, focus_section, user_thoughts, jd_signals=jd_signals, optimization_data=optimization_data)
        
        # Final Audit Layer
        audit_result = audit_resume(master_resume_content, tailored_content, optimization_data.get("authorized_synonyms"))
        audit_path = os.path.join(output_dir, f'audit_report_{company_name}.json')
        with open(audit_path, 'w', encoding='utf-8') as f:
            json.dump(audit_result, f, indent=2, ensure_ascii=False)
        
        print(f"\nAudit Verdict: {audit_result.get('final_verdict', 'UNKNOWN').upper()}")
        if audit_result.get('final_verdict') == "fail":
            print("CRITICAL: Final audit failed due to hard skill hallucinations. Check report.")
        elif audit_result.get('final_verdict') == "pass_with_warnings":
            print("NOTICE: Audit passed with warnings (check metrics or readability).")
        
        print(f"Audit report saved to {audit_path}")
        
        convert_to_pdf(tailored_content, output_pdf_path)
        print(f"\nSuccess! Files generated:\n- {output_md_path}\n- {output_pdf_path}")
        print("Done!")
    except Exception as e:
        print(f"Error occurred: {e}")

if __name__ == "__main__":
    main()
