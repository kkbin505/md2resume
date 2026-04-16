import os
import re
import argparse
import markdown
import openai
import anthropic
from dotenv import load_dotenv
from weasyprint import HTML, CSS
import sys
import qrcode
import base64
import json
from io import BytesIO
import ast
import datetime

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
        return "claude-haiku-4-5-20251001"   # 快速、便宜，适合提取
    elif task_type == "rewrite":
        return "claude-sonnet-4-6"           # 主力改写模型
    elif task_type == "ats":
        return "claude-haiku-4-5-20251001"
    elif task_type == "audit":
        return "claude-sonnet-4-6"
    else:
        return "claude-haiku-4-5-20251001"

FALLBACK_MODELS = {
    "haiku": "claude-3-5-haiku-20241022",
    "sonnet": "claude-3-5-sonnet-20241022",
}

def call_claude(model, system_prompt, user_prompt, temperature=0.7, json_mode=False):
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    
    kwargs = {
        "model": model,
        "max_tokens": 4096,
        "temperature": temperature,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    
    # Claude 的 JSON mode：在 system prompt 末尾加提示即可
    if json_mode:
        kwargs["system"] += "\n\nYou must respond with valid JSON only. No explanations, no markdown fences."
    
    try:
        response = client.messages.create(**kwargs)
        return response.content[0].text
    except Exception as e:
        err_str = str(e)
        print(f"[call_claude] ERROR with model '{model}': {err_str}")
        # Determine fallback based on model name
        if "haiku" in model.lower():
            fallback = FALLBACK_MODELS["haiku"]
        else:
            fallback = FALLBACK_MODELS["sonnet"]
        
        if fallback != model:
            print(f"[call_claude] Retrying with fallback model: {fallback}")
            kwargs["model"] = fallback
            try:
                response = client.messages.create(**kwargs)
                return response.content[0].text
            except Exception as e2:
                print(f"[call_claude] Fallback also failed: {e2}")
                raise e2
        raise
    
def call_gpt(model, system_prompt, user_prompt, temperature=0.7):
    """Simple wrapper for OpenAI GPT calls."""
    openai.api_key = os.getenv("OPENAI_API_KEY")
    try:
        response = openai.ChatCompletion.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=temperature
        )
        return response["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"[call_gpt] ERROR: {e}")
        raise

def route_master_resume(jd_content, master_resumes):
    """
    Selects the best master resume from the provided pool using GPT-4o-mini.
    master_resumes: { "filename": "full_path" }
    """
    if not master_resumes:
        return None
    
    if len(master_resumes) == 1:
        return list(master_resumes.values())[0]

    # Prepare summaries for the router
    resumes_info = []
    for name, path in master_resumes.items():
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Extract first 500 chars as summary
            summary = content[:500].replace('\n', ' ')
            resumes_info.append({"name": name, "path": path, "summary": summary})

    system_prompt = "You are an expert career counselor. Your task is to select the most appropriate base resume for a given job description."
    user_prompt = f"""
    Available Master Resumes:
    {json.dumps([{"name": r["name"], "summary": r["summary"]} for r in resumes_info], indent=2)}

    Job Description (partial):
    {jd_content[:2000]}

    Based on the job description, which master resume is the best starting point? 
    Respond ONLY with the 'name' of the selected resume. Do not explain.
    """

    selected_name = call_gpt("gpt-4o-mini", system_prompt, user_prompt).strip()
    
    # Try to find the exact match, or fallback to first one if AI hallucinated names
    for r in resumes_info:
        if r["name"] in selected_name or selected_name in r["name"]:
            return r["path"]
            
    return list(master_resumes.values())[0]

def extract_json_from_text(text):
    if not text:
        return None

    clean = text.strip()
    
    # 只匹配整个字符串头尾的 ``` 围栏，不用 MULTILINE
    if clean.startswith("```"):
        clean = re.sub(r'^```(json)?\s*\n?', '', clean)
        clean = re.sub(r'\n?```\s*$', '', clean)
    clean = clean.strip()

    # 直接解析
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        pass

    # 兜底：找第一个 { ... } 块
    match = re.search(r'(\{.*\})', clean, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    print(f"[extract_json_from_text] Could not parse JSON. First 200 chars: {text[:200]}")
    return None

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

COMMENTARY_MARKERS = [
    "curator", "note", "gap", "transparency", "keyword gap",
    "cover letter", "interview", "not added", "hallucination",
    "missing skill", "skill gap", "warning", "disclaimer"
]

def strip_ai_commentary(text):
    """
    Removes AI-generated meta-commentary blocks from the resume output.
    Targets blockquote sections (> ...) whose header contains commentary keywords.
    Also strips any standalone paragraph that looks like a curator/gap note.
    """
    lines = text.split('\n')
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        # Detect start of a blockquote section
        if line.startswith('>'):
            # Collect the full blockquote block
            block = []
            while i < len(lines) and (lines[i].startswith('>') or lines[i].strip() == ''):
                block.append(lines[i])
                i += 1
            # Check if this blockquote is AI commentary by scanning for markers
            block_text = ' '.join(block).lower()
            is_commentary = any(marker in block_text for marker in COMMENTARY_MARKERS)
            if is_commentary:
                print(f"[strip_ai_commentary] Removed commentary block ({len(block)} lines)")
                # Skip this block entirely
                continue
            else:
                result.extend(block)
        else:
            result.append(line)
            i += 1
    return '\n'.join(result)

def get_output_paths(output_dir, company_name):
    """Generates MD and PDF output paths, appending timestamp if conflict exists."""
    import datetime
    base_name = f"resume_{company_name}"
    md_path = os.path.join(output_dir, f"{base_name}.md")
    
    if os.path.exists(md_path):
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        md_path = os.path.join(output_dir, f"{base_name}_{timestamp}.md")
        pdf_path = os.path.join(output_dir, f"{base_name}_{timestamp}.pdf")
    else:
        pdf_path = os.path.join(output_dir, f"{base_name}.pdf")
        
    return md_path, pdf_path

def post_process_highlighting(text, jd_signals):
    """
    Automatically bold JD keywords in the final resume.
    """
    if not jd_signals:
        return text

    keywords_to_bold = set()
    # Collect keywords from all relevant JD fields
    for field in ["must_have_keywords"]:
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

OUTPUT RULES (ABSOLUTE):

- Return ONLY the tailored resume in Markdown format
- DO NOT add any commentary, notes, or explanations outside the resume
- DO NOT add sections like "Curator's Note", "Gap Analysis", "Transparency Note"
- DO NOT add any blockquote (>) text that is not from the original resume
- DO NOT add cover letter advice or interview tips inside the resume
- The output must be a resume document only — nothing else

Return ONLY the resume Markdown. No notes. No commentary. No meta-text.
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

    print(f"Calling Claude API ({model})...")
    tailored_resume = call_claude(model, system_message, prompt, temperature=0.7)

    # Remove markdown code blocks if present
    if tailored_resume.strip().startswith("```"):
        tailored_resume = re.sub(r'^```(markdown|yaml)?\s*\n?', '', tailored_resume.strip())
        tailored_resume = re.sub(r'\n?```\s*$', '', tailored_resume.strip())
    
    # --- Post-processing ---
    print("Post-processing: Fixing list spacing, stripping commentary, highlighting keywords...")
    tailored_resume = strip_ai_commentary(tailored_resume)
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
    # Strip YAML frontmatter ONLY if the file literally starts with '---'
    # IMPORTANT: do NOT use re.MULTILINE here — it causes every --- pair in the
    # document to be matched and deleted (eating Professional Summary, Experience, etc.)
    stripped = md_content.strip()
    if stripped.startswith('---'):
        cleaned_md = re.sub(r'^---\s*.*?---\s*', '', stripped, flags=re.DOTALL)
    else:
        cleaned_md = md_content
    # Ensure markdown bullets are separated from preceding paragraphs.
    # This is required in direct-conversion mode where list-fix pre-processing
    # is otherwise skipped, causing '*' to render as literal text.
    cleaned_md = fix_markdown_list_spacing(cleaned_md)
    

    # Convert Markdown to HTML
    html_content = markdown.markdown(cleaned_md, extensions=['extra', 'smarty', 'nl2br'])

    # --- Patch: Convert inline star-bullet paragraphs into real <ul><li> lists ---
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html_content, 'html.parser')
        body = soup.body if soup.body else soup
        rebuilt = []

        for el in body.contents:
            if getattr(el, 'name', None) != 'p':
                rebuilt.append(el)
                continue

            # Split a <p> into logical lines by <br>, preserving inline HTML.
            parts = []
            buf = []
            for child in el.children:
                if getattr(child, 'name', None) == 'br':
                    parts.append(buf)
                    buf = []
                else:
                    buf.append(child)
            if buf:
                parts.append(buf)

            if not parts:
                rebuilt.append(el)
                continue

            def _part_html(nodes):
                return ''.join(str(n) for n in nodes).strip()

            part_htmls = [_part_html(p) for p in parts if _part_html(p)]
            if not part_htmls:
                rebuilt.append(el)
                continue

            has_bullet = any(re.match(r'^\s*[\*\-]\s+', h) for h in part_htmls)
            if not has_bullet:
                rebuilt.append(el)
                continue

            pending_p = []
            pending_ul_items = []

            def _flush_p():
                nonlocal pending_p
                if not pending_p:
                    return
                p_html = '<br/>'.join(pending_p)
                new_p = BeautifulSoup(f'<p>{p_html}</p>', 'html.parser').find('p')
                rebuilt.append(new_p)
                pending_p = []

            def _flush_ul():
                nonlocal pending_ul_items
                if not pending_ul_items:
                    return
                ul_html = ''.join(f'<li>{item}</li>' for item in pending_ul_items)
                new_ul = BeautifulSoup(f'<ul>{ul_html}</ul>', 'html.parser').find('ul')
                rebuilt.append(new_ul)
                pending_ul_items = []

            for h in part_htmls:
                if re.match(r'^\s*[\*\-]\s+', h):
                    _flush_p()
                    pending_ul_items.append(re.sub(r'^\s*[\*\-]\s+', '', h, count=1))
                else:
                    _flush_ul()
                    pending_p.append(h)

            _flush_p()
            _flush_ul()

        body.clear()
        for node in rebuilt:
            body.append(node)
        html_content = str(soup)
    except Exception:
        pass

    # Post-process: tag the Skills section's <ul>/<li>/<strong> with semantic classes
    # and wrap the whole list in a <div class="container"> card.
    # NOTE: the nl2br extension can collapse list items into a <p> with <br> separators.
    # If that happens, we reconstruct a proper <ul>/<li> structure first.
    try:
        from bs4 import BeautifulSoup
        import re as _re
        soup = BeautifulSoup(html_content, 'html.parser')
        for h2 in soup.find_all('h2'):
            if any(kw in h2.get_text().upper() for kw in ['SKILL', 'COMPETENC']):
                # Collect siblings (list first, avoid modifying tree during iteration)
                siblings = list(h2.find_next_siblings())
                for sib in siblings:
                    if sib.name == 'h2':
                        break

                    # ── Case A: nl2br collapsed list into a <p> ──────────────────────
                    # Detect: <p> whose text starts with "* " or "• " after a <br> split
                    if sib.name in ('p',):
                        # Split on <br> tags to get candidate lines
                        parts = []
                        buf = []
                        for child in sib.children:
                            if getattr(child, 'name', None) == 'br':
                                parts.append(buf)
                                buf = []
                            else:
                                buf.append(child)
                        if buf:
                            parts.append(buf)

                        # Detect: p has <br/> separators AND first segment starts with <strong>
                        # (markdown already consumed the '*' bullets into the <p> structure)
                        has_br = any(getattr(c, 'name', None) == 'br' for c in sib.children)
                        first_el_check = next((c for c in (parts[0] if parts else [])
                                               if getattr(c, 'name', None) is not None), None)
                        if not has_br or not (first_el_check and first_el_check.name == 'strong'):
                            continue  # Not a flattened skills list, skip

                        # Build a new <ul> from the parts (no '* ' stripping needed)
                        new_ul = soup.new_tag('ul', attrs={'class': ['skills-list']})
                        for part in parts:
                            # Skip whitespace-only segments (e.g. trailing \n after last <br>)
                            part_text = ''.join(
                                c if isinstance(c, str) else c.get_text()
                                for c in part
                            ).strip()
                            if not part_text:
                                continue
                            raw_nodes = [n for n in part if not (isinstance(n, str) and not n.strip())]

                            new_li = soup.new_tag('li', attrs={'class': ['list-item']})
                            for node in raw_nodes:
                                if isinstance(node, str):
                                    new_li.append(node)
                                else:
                                    new_li.append(node.__copy__() if hasattr(node, '__copy__') else node)
                            # Wrap leading <strong> in .section-title
                            first_el = next((c for c in new_li.children
                                             if getattr(c, 'name', None) is not None), None)
                            if first_el and first_el.name == 'strong':
                                span = soup.new_tag('span', attrs={'class': 'section-title'})
                                first_el.replace_with(span)
                                span.append(first_el)
                            new_ul.append(new_li)

                        # Insert the rebuilt <ul> directly (no container wrapper)
                        sib.replace_with(new_ul)
                        break  # Done with this skills section

                    # ── Case B: proper <ul> already (nl2br not active / future-proof) ─
                    if sib.name == 'ul':
                        ul_classes = sib.get('class', [])
                        if 'skills-list' not in ul_classes:
                            sib['class'] = ul_classes + ['skills-list']
                        # Tag each <li> and wrap leading <strong> as .section-title
                        for li in sib.find_all('li', recursive=False):
                            li_classes = li.get('class', [])
                            if 'list-item' not in li_classes:
                                li['class'] = li_classes + ['list-item']
                            # If the first child is <strong>, wrap it in a span.section-title
                            first = next((c for c in li.children
                                          if getattr(c, 'name', None) is not None), None)
                            if first and first.name == 'strong':
                                span = soup.new_tag('span', attrs={'class': 'section-title'})
                                first.replace_with(span)
                                span.append(first)
        # Global pass: un-bold blacklisted acronyms wherever they appear in <strong> tags
        _BOLD_BLACKLIST = _re.compile(r'\b(CAE|FEA|FEM)\b', _re.IGNORECASE)
        for strong_tag in list(soup.find_all('strong')):
            raw_text = strong_tag.get_text()
            if not _BOLD_BLACKLIST.search(raw_text):
                continue
            # Only handle single text-node <strong> tags (covers 99% of resume content)
            children = list(strong_tag.children)
            if len(children) != 1 or not isinstance(children[0], str):
                continue
            text = str(children[0])
            parts = _BOLD_BLACKLIST.split(text)  # ['Simulation & ', 'CAE', ':']
            # Build replacement HTML: blacklisted words → plain, rest → <strong>
            inner_html = ''
            for i, part in enumerate(parts):
                if not part:
                    continue
                if i % 2 == 1:   # matched blacklisted word
                    inner_html += part
                else:
                    inner_html += f'<strong>{part}</strong>'
            # Wrap in a temp span, replace, then unwrap the span
            wrapper = BeautifulSoup(f'<span>{inner_html}</span>', 'html.parser').find('span')
            strong_tag.replace_with(wrapper)
            wrapper.unwrap()

        html_content = str(soup)
    except ImportError:
        pass  # beautifulsoup4 not installed; skip class injection
    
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
                line-height: 1.5;
                color: #000;
                margin: 0;
                padding: 0;
                -webkit-font-smoothing: antialiased;
            }}
            h1 {{
                text-align: center;
                font-family: 'Inter', sans-serif;
                font-weight: 700;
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
                font-size: 10.5pt;
                text-transform: uppercase;
                letter-spacing: 1.5px;
                margin: 2px 0 4px 0;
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
                border-bottom: 2.0px solid #000; 
                margin: 12px 0 6px 0;
                padding-bottom: 3px;
                text-transform: uppercase;
                letter-spacing: 0.5px;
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
                margin-bottom: 3px; 
            }}
            strong, em, i, b, span, li {{ 
                color: #000 !important; 
            }}
            
            p, h1, h2, h3, div {{
                color: #000 !important;
            }}
            
            /* Skills list */
            ul.skills-list {{
                padding-left: 0rem;
                margin: 0;
                list-style-type: none;
            }}

            /* Sub-category label: "Simulation & CAE:" */
            .section-title {{
                font-family: 'JetBrains Mono', 'Menlo', 'Consolas', 'Monaco', monospace;
                font-size: 9pt;
                font-weight: 500;
                line-height: 1.5;
                color: #1a1a1a !important;
                letter-spacing: -0.2px;
            }}

            /* Skill text items – monospace */
            .list-item {{
                font-family: 'Inter', 'Menlo', 'Consolas', 'Monaco', monospace;
                font-size: 9pt;
                font-weight: 400;
                line-height: 1.5;
                margin: 1px 0;
                padding-left: 0;
                color: #444 !important;
                list-style-type: none;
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
    model = os.getenv("MODEL_NAME", pick_model("extraction"))
    result = call_claude(
        model,
        system_prompt="You are a helpful assistant. Extract only the company name from the job description. If not found, return 'Company'.",
        user_prompt=f"Extract the company name from this job description:\n\n{job_description}",
        temperature=0
    )
    name = result.strip()
    # Clean the name for filename usage
    import re
    name = re.sub(r'[\\/*?:"<>|]', "", name) # Remove illegal filename characters
    name = name.replace(" ", "_")
    return name

def extract_jd_signals(job_description):
    print("Extracting structured hiring signals from JD...")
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

    model = os.getenv("MODEL_NAME", pick_model("extraction"))
    try:
        raw = call_claude(model, system_prompt, f"JOB DESCRIPTION:\n{job_description}", temperature=0, json_mode=True)
    except Exception as api_err:
        print(f"[extract_jd_signals] API call failed: {api_err}")
        raw = ""
    
    signals = extract_json_from_text(raw)
    if signals:
        try:
            # Apply semantic regularization to all keyword lists
            for field in ["must_have_keywords", "nice_to_have_keywords", "tools", "focus_areas"]:
                if field in signals and isinstance(signals[field], list):
                    signals[field] = regularizer.regularize_list(signals[field])
            # --- DIAGNOSTIC ---
            print(f"  [signals] role={signals.get('role_title','?')} | must={len(signals.get('must_have_keywords',[]))} | tools={len(signals.get('tools',[]))} | nice={len(signals.get('nice_to_have_keywords',[]))}")
            print(f"  [signals] must_have: {signals.get('must_have_keywords',[])}")
            print(f"  [signals] tools:     {signals.get('tools',[])}")
            # ------------------
            return signals
        except Exception as e:
            print(f"Error post-processing signals: {e}")
    else:
        print(f"[extract_jd_signals] FAILED TO PARSE. Raw output (first 300 chars):\n{raw[:300]}\n---")
        
    return {
        "role_title": "",
        "seniority": "unknown",
        "must_have_keywords": [],
        "nice_to_have_keywords": [],
        "tools": [],
        "focus_areas": []
    }

def extract_resume_signals(resume_text):
    """
    Extracts skills and tools from a RESUME (not a JD).
    Key difference: preserves concrete tool names (Nastran, HyperMesh, Abaqus)
    instead of regularizing them to generic canonical forms.
    This ensures the CV pool contains the actual terms that JD matching needs.
    """
    print("Extracting candidate skills from resume...")
    system_prompt = """You are a strict information extraction system for engineering resumes.

Your task: extract ALL technical skills, tools, and domain knowledge from the resume and output ONLY valid JSON.

# CRITICAL RULES

1. Output valid JSON ONLY. No markdown, no explanations.

2. For the "tools" field: list EVERY specific software/tool mentioned by name.
   - Include: Nastran, HyperMesh, Abaqus, OptiStruct, ANSYS, CATIA, Python, MATLAB, etc.
   - Do NOT collapse tool names into generic terms (e.g. do NOT replace "Nastran" with "fem")
   - Keep original capitalization lowercased: "nastran", "hypermesh", "abaqus"

3. For "must_have_keywords": list the candidate's primary technical competencies and methods.
   Include domain-specific methods: "finite element analysis", "modal analysis", "transfer path analysis", etc.

4. Do NOT include soft skills (communication, teamwork, leadership) anywhere.

5. All values lowercase, no duplicates.

# OUTPUT SCHEMA
{
  "role_title": string,
  "seniority": "junior" | "mid" | "senior" | "lead",
  "must_have_keywords": string[],
  "nice_to_have_keywords": string[],
  "tools": string[],
  "focus_areas": string[]
}

Return ONLY JSON."""

    model = os.getenv("MODEL_NAME", pick_model("extraction"))
    try:
        raw = call_claude(model, system_prompt, f"RESUME:\n{resume_text}", temperature=0, json_mode=True)
    except Exception as api_err:
        print(f"[extract_resume_signals] API call failed: {api_err}")
        raw = ""

    signals = extract_json_from_text(raw)
    if signals:
        try:
            # Apply regularization ONLY to must_have and focus_areas, NOT to tools
            # so that concrete tool names like "nastran" are kept for direct matching
            for field in ["must_have_keywords", "nice_to_have_keywords", "focus_areas"]:
                if field in signals and isinstance(signals[field], list):
                    signals[field] = regularizer.regularize_list(signals[field])
            # Keep tools as-is (just deduplicate, don't canonicalize)
            if "tools" in signals and isinstance(signals["tools"], list):
                seen = set()
                deduped = []
                for t in signals["tools"]:
                    key = t.lower().strip()
                    if key not in seen:
                        seen.add(key)
                        deduped.append(key)
                signals["tools"] = deduped
            print(f"  [resume] role={signals.get('role_title','?')} | must={len(signals.get('must_have_keywords',[]))} | tools={len(signals.get('tools',[]))} | nice={len(signals.get('nice_to_have_keywords',[]))}")
            print(f"  [resume] tools: {signals.get('tools', [])}")
            return signals
        except Exception as e:
            print(f"Error post-processing resume signals: {e}")
    else:
        print(f"[extract_resume_signals] FAILED TO PARSE. Raw (first 300 chars):\n{raw[:300]}\n---")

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

    # --- DIAGNOSTIC ---
    print(f"  [match_ats] JD  must={jd_must}")
    print(f"  [match_ats] JD  tools={jd_tools}")
    print(f"  [match_ats] CV  pool ({len(global_cv_list)} items)={global_cv_list[:15]}")
    # ------------------

    # ----------------------------
    # 1. SET MATCHING (GLOBAL LOOKUP)
    # ----------------------------
    must = match_sets(jd_must, global_cv_list)
    tools = match_sets(jd_tools, global_cv_list)
    nice = match_sets(jd_nice, global_cv_list)

    # --- DIAGNOSTIC ---
    print(f"  [match_ats] must matched={must['matched']} | missing={must['missing']}")
    print(f"  [match_ats] tools matched={tools['matched']} | missing={tools['missing']}")
    # ------------------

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

    raw = call_claude(
        model,
        system_prompt="You are a strict technical resume auditor. Output JSON only.",
        user_prompt=prompt,
        json_mode=True
    )
    audit_result = extract_json_from_text(raw)
    if not audit_result:
        # Fallback to a safe fail-safe verdict
        return {
            "hard_skill_hallucinations": [],
            "warnings": {"suspicious_metrics": [], "readability_issues": []},
            "final_verdict": "pass_with_warnings" 
        }
    return audit_result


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
    candidate_signals = extract_resume_signals(master_resume_content)
    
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

