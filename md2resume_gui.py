import os
import re
import gradio as gr
from tailor_resume import (
    tailor_resume, 
    convert_to_pdf, 
    extract_company_name, 
    generate_qr_code, 
    extract_jd_signals, 
    extract_resume_signals,
    match_ats, 
    optimize_resume, 
    audit_resume,
    audit_resume,
    post_process_highlighting,
    route_master_resume,
    get_output_paths
)

import markdown
import json
import time
from job_finder import JobTracker, save_jobs_to_json, fetch_all_jobs, fetch_all_jobs_generator, pre_filter_jobs, rank_jobs_with_gpt

# Initialize Job Tracker
# You can set spreadsheet_name and credentials_path via .env or config.json
DEFAULT_CREDS = r"D:\LiZhen\Github\SimpleClaw\assistant\credentials\credentials.json"
GOOGLE_CREDS = os.environ.get("GOOGLE_SHEETS_CREDENTIALS_PATH", DEFAULT_CREDS)
GOOGLE_SHEET_NAME = os.environ.get("GOOGLE_SHEET_NAME", "Job Tracking")
tracker = JobTracker(spreadsheet_name=GOOGLE_SHEET_NAME, credentials_path=GOOGLE_CREDS)

# 加载用户配置文件
config_path = os.path.join('input', 'config.json')
with open(config_path, 'r', encoding='utf-8') as f:
    profile = json.load(f)
    if "desired_roles" not in profile: profile["desired_roles"] = []
    if "locations" not in profile: profile["locations"] = []

# Load and format the content from master_resume_GM.md
resume_path = os.path.join('input', 'master_resume_GM.md')
if os.path.exists(resume_path):
    with open(resume_path, 'r', encoding='utf-8') as f:
        formatted_content = f.read()
else:
    formatted_content = "Resume content not found."

def render_jd_html(jd_content, jd_signals=None):
    """
    Renders JD content as clean HTML for the preview area, highlighting key signals if provided.
    """
    if not jd_content:
        return "<p style='color: #8b949e;'>No job description provided.</p>", []

    # Simple formatting: preserve line breaks and bold keywords
    html = jd_content.replace('\n', '<br>')
    
    if jd_signals and 'keywords' in jd_signals:
        for kw in jd_signals['keywords']:
            # case-insensitive replacement for highlighting
            import re
            pattern = re.compile(re.escape(kw), re.IGNORECASE)
            html = pattern.sub(r"<span style='background: #388bfd33; border-bottom: 2px solid #388bfd; font-weight: bold;'>\g<0></span>", html)

    styled_html = f"""
    <div style="font-family: 'Inter', sans-serif; color: #e6edf3; line-height: 1.6; font-size: 14px;">
        {html}
    </div>
    """
    return styled_html, []

# 新增：保存职位为 jobs.json
def save_jobs_json(jobs):
    output_dir = 'output'
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    filename = os.path.join(output_dir, 'jobs.json')
    save_jobs_to_json(jobs, filename)
    return filename

def render_preview(md_content):
    qr_url = "https://your-portfolio.net"
    config_path = os.path.join('input', 'config.json')
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                qr_url = config.get('qr_url', qr_url)
        except:
            pass
    
    qr_base64 = generate_qr_code(qr_url)
    
    # Convert the markdown content to HTML to ensure it renders correctly alongside the QR code
    content_html = markdown.markdown(md_content, extensions=['extra', 'smarty', 'sane_lists', 'nl2br'])
    
    # Simulate the PDF layout in the preview with a forced black text color for all elements
    header_html = f"""
    <div class="resume-preview-container" style="background-color: white; color: #000 !important; padding: 25px; border-radius: 8px; font-family: 'Inter', sans-serif; min-height: 800px; line-height: 1.4; border: 1px solid #ddd; max-height: 700px; overflow-y: auto;">
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
        <style>
            .resume-preview-container h1, 
            .resume-preview-container h2, 
            .resume-preview-container h3, 
            .resume-preview-container p, 
            .resume-preview-container li, 
            .resume-preview-container em,
            .resume-preview-container i,
            .resume-preview-container span,
            .resume-preview-container a,
            .resume-preview-container strong {{
                color: #000 !important;
            }}
            .resume-preview-container h1 {{ 
                font-family: 'Inter', sans-serif;
                font-size: 22pt; 
                font-weight: 700;
                margin-bottom: 0px; 
                text-align: center; 
                letter-spacing: -0.5px;
            }}
            .resume-preview-container h2 {{ 
                font-family: 'Inter', sans-serif;
                font-size: 11pt; 
                font-weight: 700;
                border-bottom: 1.5px solid #000; 
                margin-top: 20px; 
                margin-bottom: 8px;
                text-transform: uppercase; 
                letter-spacing: 0.8px;
            }}
            .resume-preview-container h3 {{
                font-family: 'Inter', sans-serif;
                font-size: 10pt;
                font-weight: 600;
                margin-top: 8px;
                display: flex;
                justify-content: space-between;
            }}
            .resume-preview-container ul {{ padding-left: 18px; margin-top: 4px; }}
            .resume-preview-container li {{ margin-bottom: 2px; }}
            .resume-preview-container a {{ color: #000; text-decoration: underline; }}
            /* First paragraph after h1 as title */
            .resume-preview-container h1 + p {{
                text-align: center;
                font-family: 'Inter', sans-serif;
                font-size: 10pt;
                text-transform: uppercase;
                letter-spacing: 1px;
                margin-top: 0;
                font-weight: 500;
                color: #444 !important;
            }}
            /* Second paragraph as contact */
            .resume-preview-container h1 + p + p {{
                text-align: center;
                font-size: 8.5pt;
                color: #666 !important;
                margin-top: -2px;
            }}
        </style>
        <div style="float: right;">
            <img src="{qr_base64}" width="80" height="80" style="border: 1px solid #ddd;">
        </div>
        <div style="padding-top: 10px;">
            {content_html}
        </div>
    </div>
    """
    return header_html

def process_resume(master_path, jd_path, focus_section, user_thoughts):
    if master_path is None or jd_path is None:
        return "Please provide both Master Resume and Job Description.", None, None, "N/A", {}
    
    # Handle Gradio file objects if passed
    if hasattr(master_path, 'name'): master_path = master_path.name
    if hasattr(jd_path, 'name'): jd_path = jd_path.name

    with open(master_path, 'r', encoding='utf-8') as f:
        master_content = f.read()
    with open(jd_path, 'r', encoding='utf-8') as f:
        jd_content = f.read()
        
    # [Step 1] Extraction & Pre-check
    company_name = extract_company_name(jd_content)
    jd_signals = extract_jd_signals(jd_content)
    candidate_signals = extract_resume_signals(master_content)
    
    # [Step 2] ATS Score Pre-check
    ats_result = match_ats(jd_signals, candidate_signals)
    score = ats_result.get("match_score", 0)
    level = ats_result.get("match_level", "low").upper()
    
    ats_display = f"ATS Score: {score}/100 ({level})"
    if score < 40:
        ats_display += " ⚠️ WARNING: Low match score (<40%). Consider manual optimization."
    
    # [Step 3] Optimization Engine
    optimization_data = optimize_resume(jd_signals, candidate_signals, master_content)
    
    output_dir = 'output'
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    output_md_path, output_pdf_path = get_output_paths(output_dir, company_name)
    
    # [Step 4] Tailoring
    md_content = tailor_resume(master_path, jd_path, output_md_path, focus_section, user_thoughts, jd_signals=jd_signals, optimization_data=optimization_data)
    
    # [Step 5] Final Audit
    audit_report = audit_resume(master_content, md_content, optimization_data.get("authorized_synonyms"))
    
    # Convert to PDF
    success = convert_to_pdf(md_content, output_pdf_path)
    
    jd_html, _ = render_jd_html(jd_content, jd_signals)
    
    if not success:
        return md_content, None, output_md_path, ats_display + " ❌ PDF Error: File locked. Close the PDF and try again.", audit_report, jd_signals, master_content, jd_html
    
    return md_content, output_pdf_path, output_md_path, ats_display, audit_report, jd_signals, master_content, jd_html

def format_job_details_from_state(full_data, evt: gr.SelectData):
    """Formats selected job data using the hidden full data state."""
    if evt.index is None or not full_data or evt.index[0] >= len(full_data):
        return "点击职位查看详情..."
    
    try:
        job = full_data[evt.index[0]]
        
        title = job.get("title", "N/A")
        company = job.get("company", "N/A")
        location = job.get("location", "N/A")
        score = job.get("score", "N/A")
        url = job.get("url", "#")
        desc = job.get("description", "No description available")
        
        md = f"### 🏢 {title} @ {company}\n"
        md += f"**📍 Location:** {location} | **📊 Match Score:** {score}\n\n"
        
        if url and url != "#":
            md += f"🔗 **[点击此处打开原始投递网址]({url})**\n\n"
        
        md += "---\n"
        md += f"#### 职位描述 (Job Description):\n\n{desc}"
        return md
    except Exception as e:
        return f"解析详情时出错: {str(e)}"

def run_batch_tailoring(job_df, master_pool_files, full_job_data, progress=gr.Progress()):
    if job_df is None or len(job_df) == 0:
        return "No jobs to process."
    
    if not master_pool_files:
        return "Please select at least one Master Resume for the pool."

    if not full_job_data:
        return "Internal Error: Missing job source data."

    selected_indices = job_df.index[job_df['Select'] == True].tolist()
    if not selected_indices:
        return "No jobs selected. Please check the 'Select' box for jobs you like."

    # Map pool names to paths
    master_resumes = {os.path.basename(f.name): f.name for f in master_pool_files}
    
    results = []
    output_dir = 'output'
    if not os.path.exists(output_dir): os.makedirs(output_dir)
    
    for i, idx in enumerate(selected_indices):
        job = full_job_data[idx]
        title = job.get('title', 'Unknown')
        company = job.get('company', 'Unknown')
        description = job.get('description', '')
        
        progress(i/len(selected_indices), desc=f"Processing {company} - {title}...")
        
        # 1. Select best master resume
        best_master_path = route_master_resume(description, master_resumes)
        
        # 2. Save JD to temp file
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as tmp_jd:
            tmp_jd.write(description)
            tmp_jd_path = tmp_jd.name
            
        try:
            # 3. Process
            res = process_resume(best_master_path, tmp_jd_path, None, None)
            md_content, pdf_path, md_path, ats_display, audit_report, jd_signals, master_content, jd_html = res
            
            # 4. Mark as applied in tracker
            tracker.mark_applied(job.get('url'))
            
            results.append(f"✅ <b>{company}</b>: Generated <a href='file:///{os.path.abspath(pdf_path)}' target='_blank'>PDF</a> and <a href='file:///{os.path.abspath(md_path)}' target='_blank'>Markdown</a>. ({ats_display})")
        except Exception as e:
            results.append(f"❌ <b>{company}</b>: Error: {str(e)}")
        finally:
            if os.path.exists(tmp_jd_path): os.remove(tmp_jd_path)
            
    return "<div style='padding: 10px; background: #0d1117; border-radius: 8px; border: 1px solid #30363d;'>" + "<br>".join(results) + "</div>"

def update_pdf(md_content, md_file_path, jd_signals, master_content):
    if not md_file_path:
        return None, "N/A", "N/A", {}
    
    pdf_path = md_file_path.replace('.md', '.pdf')
    
    # Save the manual edits back to the .md file
    with open(md_file_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    # [Step 1] Re-extract signals from edited markdown
    new_candidate_signals = extract_resume_signals(md_content)
    
    # [Step 2] Re-run ATS Match
    ats_result = match_ats(jd_signals, new_candidate_signals)
    score = ats_result.get("match_score", 0)
    level = ats_result.get("match_level", "low").upper()
    ats_display = f"ATS Score: {score}/100 ({level})"
    if score < 40:
        ats_display += " ⚠️ WARNING: Low match score (<40%). Consider manual optimization."
        
    # [Step 3] Re-run Audit
    audit_info = audit_resume(master_content, md_content)
    verdict = audit_info.get("final_verdict", "N/A").upper()
    verdict_color = "green" if verdict == "PASS" else "orange" if verdict == "PASS_WITH_WARNINGS" else "red"
    audit_md = f"Final Audit: <span style='color:{verdict_color}; font-weight:bold;'>{verdict}</span>"

    # [Step 4] Regenerate PDF
    success = convert_to_pdf(md_content, pdf_path)
    preview_html = render_preview(md_content)
    if not success:
        gr.Warning("⚠️ PDF Error: Could not overwrite the file. Is it open in another app?")
        return None, ats_display, audit_md, audit_info, preview_html
        
    return pdf_path, ats_display, audit_md, audit_info, preview_html

def get_sections(master_file):
    if master_file is None:
        return gr.update(choices=[])
    with open(master_file.name, 'r', encoding='utf-8') as f:
        content = f.read()
    sections = re.findall(r'^##\s+(.*)', content, re.MULTILINE)
    return gr.update(choices=["General/Full Resume"] + sections, value="General/Full Resume")

def get_profile_templates():
    """Scans the input directory for profile templates."""
    input_dir = 'input'
    if not os.path.exists(input_dir):
        return []
    
    # Matches files like profile_*.md, 用户画像_*.md or any .md that contains "profile" or "画像"
    templates = []
    for f in os.listdir(input_dir):
        if f.endswith('.md'):
            fl = f.lower()
            if 'profile' in fl or '画像' in fl:
                templates.append(f)
    return sorted(templates)

def load_profile_template(template_name):
    """Loads a profile template from the input directory."""
    if not template_name:
        return "", "", "", "", ""
    path = os.path.join('input', template_name)
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
            roles, locations = parse_profile_fields(content)
            # Sync both tabs: (content, Tab2_Roles, Tab3_Roles, Tab2_Locs, Tab3_Locs)
            return content, roles, roles, locations, locations
    except Exception as e:
        err = f"Error loading template: {str(e)}"
        return err, "", "", "", ""

def parse_profile_fields(content):
    """
    Parses roles and locations from the profile markdown.
    """
    roles = ""
    locations = ""
    
    # Improved regex: matches line starting with keyword, captures until end of line, then strips punctuation
    roles_match = re.search(r'(?:Target Roles|求职意向|目标职位)\s*[:：]\s*(.*)', content, re.IGNORECASE)
    if roles_match:
        roles = roles_match.group(1).strip().rstrip('。.')
    
    locs_match = re.search(r'(?:Preferred Locations|期望地点|地点)\s*[:：]\s*(.*)', content, re.IGNORECASE)
    if locs_match:
        locations = locs_match.group(1).strip().rstrip('。.')
        
    return roles, locations

# Premium CSS for a clean look
css = """
body {
    margin: 0 !important;
    padding: 0 !important;
}
.gradio-container {
    font-family: 'Inter', -apple-system, sans-serif !important;
    max-width: none !important;
    width: 100% !important;
    margin: 0 !important;
    padding: 0 4px !important;
}
.gradio-container > .main, .gradio-container > .wrap, .gradio-container > .container {
    max-width: 100% !important;
    padding: 0 !important;
}
#title-container {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 10px;
    padding: 10px 15px;
    background: #161b22;
    border-radius: 12px;
    border: 1px solid #30363d;
}
#title {
    margin: 0;
    font-size: 26px;
    font-weight: 800;
    background: linear-gradient(90deg, #58a6ff, #bc8cff);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.menu-row {
    background: #0d1117;
    padding: 10px;
    border-radius: 10px;
    border: 1px solid #30363d;
    margin-bottom: 15px;
}
.full-height {
    height: 700px !important;
}
.compact-file-upload {
    min-width: 150px !important;
}
/* 强制针对 Gradio CodeMirror 6 的自动换行逻辑 */
.cm-editor, .cm-content, .cm-line {
    white-space: pre-wrap !important;
    word-break: break-word !important;
    overflow-wrap: anywhere !important;
}
.cm-scroller {
    overflow-x: hidden !important;
    white-space: pre-wrap !important;
}
#resume-editor .cm-content {
    max-width: 100% !important;
    white-space: pre-wrap !important;
}
.jd-preview-area {
    background: #161b22 !important;
    border: 1px solid #30363d !important;
    border-radius: 8px !important;
    padding: 15px !important;
    margin-top: 10px !important;
    max-height: 400px;
    overflow-y: auto;
}
"""

# --- 集成找工作功能 ---
import time
from job_finder import JobTracker, save_jobs_to_json, fetch_all_jobs, fetch_all_jobs_generator, pre_filter_jobs, rank_jobs_with_gpt

def display_ranked_jobs(desired_roles, locations, user_profile, use_gpt=True):
    """
    获取、预处理并显示职位。支持流式更新（每 5 秒刷新一次）。
    """
    import pandas as pd
    import traceback
    
    if use_gpt:
        cols = ["Select", "Score", "Status", "Resume", "Title", "Company", "Location", "URL"]
    else:
        cols = ["Select", "Status", "Resume", "Title", "Company", "Location", "URL"]

    try:
        profile = {
            "desired_roles": [role.strip() for role in desired_roles.split(",") if role.strip()],
            "locations": [location.strip() for location in locations.split(",") if location.strip()]
        }
        exclude_list = ["Technician", "Developer", "Architect", "Skillbridge", "DBA"]
        
        all_found_jobs = []
        last_yield_time = time.time()

        # 流式抓取
        for batch_jobs in fetch_all_jobs_generator(profile):
            if not batch_jobs:
                continue
                
            # 预处理与去重同步
            filtered = pre_filter_jobs(batch_jobs, exclude_list)
            processed = tracker.add_jobs(filtered)
            all_found_jobs.extend(processed)
            
            # 每 5 秒强制刷新一次界面
            if time.time() - last_yield_time > 5:
                df_data = []
                for job in all_found_jobs:
                    row = {
                        "Select": False,
                        "Status": job.get("tracking_status", "New"),
                        "Resume": job.get("resume_generated", "No"),
                        "Title": job.get("title", ""),
                        "Company": job.get("company", ""),
                        "Location": job.get("location", ""),
                        "URL": job.get("url", "#")
                    }
                    if use_gpt: row["Score"] = 0
                    df_data.append(row)
                
                df = pd.DataFrame(df_data, columns=cols)
                yield df, all_found_jobs
                last_yield_time = time.time()

        # 抓取结束后的最终处理
        if use_gpt and all_found_jobs:
            # GPT 模式：对所有抓取到的职位进行打分重排
            final_jobs = rank_jobs_with_gpt(all_found_jobs, user_profile)
        else:
            final_jobs = all_found_jobs

        # 生成最终表格
        df_data = []
        for job in final_jobs:
            row = {
                "Select": False,
                "Status": job.get("tracking_status", "New"),
                "Resume": job.get("resume_generated", "No"),
                "Title": job.get("title", ""),
                "Company": job.get("company", ""),
                "Location": job.get("location", ""),
                "URL": job.get("url", "#")
            }
            if use_gpt: row["Score"] = job.get("score", 0)
            df_data.append(row)
        
        # 显式构造 DataFrame 并选择列，处理搜索结果为空的情况
        df = pd.DataFrame(df_data, columns=cols)
        yield df, final_jobs

    except Exception as e:
        error_msg = f"发生致命错误: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        # 构造一个包含错误信息的行显示在表格中
        err_row = {c: "ERROR" for c in cols}
        err_row["Title"] = f"CRITICAL ERROR: {str(e)}"
        err_row["Company"] = "Click terminal for details"
        df_err = pd.DataFrame([err_row], columns=cols)
        yield df_err, []

def search_jobs_tab2(role, location, profile):
    """Wrapper for Tab 2 search to handle generator yielding correctly."""
    yield from display_ranked_jobs(role, location, profile, use_gpt=False)

def search_jobs_tab3(role, location, profile):
    """Wrapper for Tab 3 search to handle generator yielding correctly."""
    yield from display_ranked_jobs(role, location, profile, use_gpt=True)

with gr.Blocks() as demo:
    with gr.Row(elem_id="title-container"):
        gr.Markdown("# 🚀 AI Resume Tailor", elem_id="title")
        with gr.Row():
            ats_score_label = gr.Markdown("ATS Score: N/A", elem_id="ats-score")
            audit_verdict_label = gr.Markdown("Audit: N/A", elem_id="audit-verdict")

    # [Logic Start] Discover templates and prepare initial values
    templates = get_profile_templates()
    default_template = "profile_default.md" if "profile_default.md" in templates else (templates[0] if templates else None)
    
    # Sync: (Tab1_Profile, Tab2_Roles, Tab3_Roles, Tab2_Locs, Tab3_Locs)
    default_vals = load_profile_template(default_template) if default_template else ("", "", "", "", "")

    # State for Job Data
    current_md_path = gr.State("")
    jd_signals_state = gr.State({})
    master_content_state = gr.State("")
    full_job_data_tab2 = gr.State([])
    full_job_data_tab3 = gr.State([])

    # Global Configuration Section
    with gr.Accordion("⚙️ 全局配置与画像设置 (Global Settings)", open=True):
        with gr.Row():
            with gr.Column(scale=2):
                with gr.Row():
                    user_profile_template = gr.Dropdown(
                        choices=templates,
                        label="📋 画像模板",
                        value=default_template,
                        scale=3
                    )
                    refresh_templates_btn = gr.Button("🔄", scale=1)
                
                user_profile_input = gr.Textbox(
                    label="用户画像 (用于辅助职位排序和简历定制)",
                    placeholder="请导入模板或手动输入背景描述...",
                    value=default_vals[0],
                    lines=4
                )
            
            with gr.Column(scale=1):
                master_pool_input = gr.File(
                    label="📚 备选 Master 简历库 (多选，用于批量处理时自动匹配)", 
                    file_types=[".md"], 
                    file_count="multiple"
                )

    with gr.Tabs():
        # ==================== Tab 1: Resume Tailoring ====================
        with gr.Tab("✨ 改简历"):
            # Menu / Inputs at the top, minimized
            with gr.Row(variant="panel", elem_classes="menu-row"):
                with gr.Column(scale=4):
                    with gr.Row():
                        master_input = gr.File(label="📄 Master Resume", file_types=[".md"], scale=1)
                        jd_input = gr.File(label="📝 Job Description", file_types=[".txt"], scale=1)
                        
                        with gr.Column(scale=1):
                            section_dropdown = gr.Dropdown(
                                choices=["General/Full Resume"], 
                                label="🎯 Section", 
                                value="General/Full Resume"
                            )
                            thoughts_input = gr.Textbox(
                                label="💡 Thoughts", 
                                placeholder="Highlight automation...",
                                lines=1
                            )
                
                with gr.Column(scale=1):
                    run_btn = gr.Button("✨ AI Tailor", variant="primary")
                    update_btn = gr.Button("🔄 Update PDF", variant="secondary")
                    pdf_output = gr.File(label="📥 Download PDF", interactive=False)

            # Main area: JD on Left, Resume on Right
            with gr.Row():
                # Left Side: Job Description
                with gr.Column(scale=1):
                    gr.Markdown("### 📜 Job Description Analysis")
                    jd_display = gr.HTML(label="JD Content")
                    
                    with gr.Accordion("🔍 Detailed Audit Report", open=False):
                        audit_json_display = gr.JSON(label="Audit Items")
                
                # Right Side: Resume Editor
                with gr.Column(scale=1):
                    gr.Markdown("### ✏️ Tailored Resume")
                    with gr.Tabs():
                        with gr.Tab("✏️ Edit Markdown"):
                            md_editor = gr.Code(
                                label="", 
                                language="markdown", 
                                interactive=True,
                                lines=28,
                                elem_id="resume-editor"
                            )
                        with gr.Tab("👁️ Preview Effect"):
                            md_preview = gr.HTML(label="Rendered Preview")

            # Update both editor and preview on initial run
            def initial_run(*args):
                md, pdf, path, ats_info, audit_info, jd_sigs, master_txt, jd_html = process_resume(*args)
                preview_html = render_preview(md)
                verdict = audit_info.get("final_verdict", "N/A").upper()
                verdict_color = "green" if verdict == "PASS" else "orange" if verdict == "PASS_WITH_WARNINGS" else "red"
                audit_md = f"Audit: <span style='color:{verdict_color}; font-weight:bold;'>{verdict}</span>"
                
                return md, preview_html, pdf, path, ats_info, audit_md, audit_info, jd_sigs, master_txt, jd_html

            master_input.change(get_sections, inputs=[master_input], outputs=[section_dropdown])

            run_btn.click(
                fn=initial_run,
                inputs=[master_input, jd_input, section_dropdown, thoughts_input],
                outputs=[md_editor, md_preview, pdf_output, current_md_path, ats_score_label, audit_verdict_label, audit_json_display, jd_signals_state, master_content_state, jd_display]
            )

            # Sync editor with preview when editing
            md_editor.change(fn=render_preview, inputs=[md_editor], outputs=[md_preview])

            update_btn.click(
                fn=update_pdf,
                inputs=[md_editor, current_md_path, jd_signals_state, master_content_state],
                outputs=[pdf_output, ats_score_label, audit_verdict_label, audit_json_display, md_preview]
            )

        # ==================== Tab 2: Job Search ====================
        with gr.Tab("🔎 找工作"):
            with gr.Row():
                with gr.Column(scale=1):  # Narrower left column
                    role_input = gr.Textbox(label="岗位关键词", placeholder="如: CAE Engineer...", value=default_vals[1], lines=2)
                    location_input = gr.Textbox(label="地点", placeholder="如: California, Remote", value=default_vals[3], lines=1)
                    search_btn = gr.Button("🔍 搜索职位", variant="primary")
                
                with gr.Column(scale=4):  # Wider right column
                    job_results = gr.Dataframe(
                        label="搜索结果 (可勾选后在'职位推荐'页批量生成)",
                        headers=["Select", "Status", "Resume", "Title", "Company", "Location", "URL"],
                        datatype=["bool", "str", "str", "str", "str", "str", "str"],
                        interactive=True
                    )
                    job_detail_preview_1 = gr.Markdown("点击上方职位查看完整详情和投递链接...", elem_classes="jd-preview-area")
            
            search_btn.click(
                fn=search_jobs_tab2, 
                inputs=[role_input, location_input, user_profile_input], 
                outputs=[job_results, full_job_data_tab2]
            )
            job_results.select(fn=format_job_details_from_state, inputs=[full_job_data_tab2], outputs=[job_detail_preview_1])

        # ==================== Tab 3: 职位推荐 ====================
        with gr.Tab("🔎 职位推荐"):
            gr.Markdown("## 职位推荐、勾选与自动生成")

            with gr.Row():
                with gr.Column(scale=1):  # Narrower left column
                    desired_roles_input = gr.Textbox(label="岗位关键词", placeholder="如: NVH Engineer...", value=default_vals[2])
                    locations_input = gr.Textbox(label="地点", placeholder="如: California, Remote", value=default_vals[4])
                    search_button = gr.Button("🔍 搜索并精准排序职位", variant="primary")
                    batch_run_btn = gr.Button("⚡ 开始批量生成简历", variant="secondary")
                    batch_status = gr.HTML(label="执行状态")

                with gr.Column(scale=4):  # Wider right column
                    job_results_output = gr.Dataframe(
                        label="职位列表 (勾选后点击下方按钮生成)",
                        headers=["Select", "Score", "Status", "Resume", "Title", "Company", "Location", "URL"],
                        datatype=["bool", "number", "str", "str", "str", "str", "str", "str"],
                        interactive=True,
                        column_widths=["6%", "6%", "10%", "10%", "18%", "18%", "16%", "16%"]
                    )
                    job_detail_preview_2 = gr.Markdown("点击上方职位查看完整详情和投递链接...", elem_classes="jd-preview-area")

            search_button.click(
                fn=search_jobs_tab3,
                inputs=[desired_roles_input, locations_input, user_profile_input],
                outputs=[job_results_output, full_job_data_tab3]
            )
            job_results_output.select(fn=format_job_details_from_state, inputs=[full_job_data_tab3], outputs=[job_detail_preview_2])
            
            batch_run_btn.click(
                fn=run_batch_tailoring,
                inputs=[job_results_output, master_pool_input, full_job_data_tab3],
                outputs=[batch_status]
            )

            # Profile template logic: sync Profile Content, Roles, and Locations
            user_profile_template.change(
                fn=load_profile_template,
                inputs=[user_profile_template],
                outputs=[user_profile_input, role_input, desired_roles_input, location_input, locations_input]
            )
            
            refresh_templates_btn.click(
                fn=lambda: gr.update(choices=get_profile_templates()),
                outputs=[user_profile_template]
            )

if __name__ == "__main__":
    demo.launch(inbrowser=True, theme=gr.themes.Soft(), css=css)
