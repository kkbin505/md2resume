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
    post_process_highlighting
)

import markdown
from job_finder import save_jobs_to_json, fetch_all_jobs, pre_filter_jobs, rank_jobs_with_gpt

import json

# 加载用户配置文件
config_path = os.path.join('input', 'config.json')
with open(config_path, 'r', encoding='utf-8') as f:
    profile = json.load(f)

# Load and format the content from master_resume_GM.md
resume_path = os.path.join('input', 'master_resume_GM.md')
if os.path.exists(resume_path):
    with open(resume_path, 'r', encoding='utf-8') as f:
        formatted_content = f.read()
else:
    formatted_content = "Resume content not found."

def render_jd_html(jd_content, jd_signals=None):
    if not jd_content:
        return "<p>No job description provided.</p>"
    # Fetch all jobs based on the user's profile
    jobs = fetch_all_jobs(profile)

    # Include detailed job descriptions and scores
    job_list = []
    for job in jobs:
        job_list.append({
            "title": job.get("title", "Unknown Title"),
            "company": job.get("company", "Unknown Company"),
            "location": job.get("location", "Unknown Location"),
            "score": job.get("score", "N/A"),  # Include score if available
            "description": job.get("description", "No description available."),
            "url": job.get("url", "#")
        })

    # Format the job list as HTML for display
    job_html = "<ul>"
    for job in job_list:
        job_html += f"<li><strong>{job['title']}</strong> at {job['company']} ({job['location']})<br>"
        job_html += f"Score: {job['score']}<br>"
        job_html += f"Description: {job['description']}<br>"
        if job['url'] and job['url'] != "#":
            job_html += f"<a href='{job['url']}' target='_blank'>Job Link</a>"
        job_html += "</li><br>"
    job_html += "</ul>"

    return job_html, jobs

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
                font-family: 'JetBrains Mono', monospace;
                font-size: 11pt; 
                font-weight: 700;
                border-bottom: 2px solid #ccc; 
                margin-top: 15px; 
                margin-bottom: 5px;
                text-transform: uppercase; 
                letter-spacing: 0.5px;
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
                font-family: 'JetBrains Mono', monospace;
                font-size: 10pt;
                text-transform: uppercase;
                letter-spacing: 1px;
                margin-top: 0;
                color: #555 !important;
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

def process_resume(master_file, jd_file, focus_section, user_thoughts):
    if master_file is None or jd_file is None:
        return "Please upload both Master Resume and Job Description.", None, None, "N/A", {}
    
    # Save uploaded files temporarily if they are not in the right place
    master_path = master_file.name
    jd_path = jd_file.name
    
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
        
    output_md_path = os.path.join(output_dir, f'resume_{company_name}.md')
    output_pdf_path = os.path.join(output_dir, f'resume_{company_name}.pdf')
    
    # [Step 4] Tailoring
    md_content = tailor_resume(master_path, jd_path, output_md_path, focus_section, user_thoughts, jd_signals=jd_signals, optimization_data=optimization_data)
    
    # [Step 5] Final Audit
    audit_report = audit_resume(master_content, md_content, optimization_data.get("authorized_synonyms"))
    
    # Convert to PDF
    success = convert_to_pdf(md_content, output_pdf_path)
    
    jd_html = render_jd_html(jd_content, jd_signals)
    
    if not success:
        return md_content, None, output_md_path, ats_display + " ❌ PDF Error: File locked. Close the PDF and try again.", audit_report, jd_signals, master_content, jd_html
    
    return md_content, output_pdf_path, output_md_path, ats_display, audit_report, jd_signals, master_content, jd_html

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
/* 处理 Gradio 内部容器的宽度限制 */
#resume-editor .cm-content {
    max-width: 100% !important;
    white-space: pre-wrap !important;
}
"""

# --- 集成找工作功能 ---
from job_finder import fetch_all_jobs, pre_filter_jobs, rank_jobs_with_gpt

def display_ranked_jobs(desired_roles, locations, user_profile):
    """
    获取、预处理并排序职位，并返回排序后的职位列表。

    :param desired_roles: 岗位关键词（逗号分隔）
    :param locations: 地点（逗号分隔）
    :param user_profile: 用户画像
    :return: 排序后的职位列表
    """
    profile = {
        "desired_roles": [role.strip() for role in desired_roles.split(",") if role.strip()],
        "locations": [location.strip() for location in locations.split(",") if location.strip()]
    }

    exclude_list = ["Technician", "Developer", "Architect", "Skillbridge", "DBA"]

    # 获取职位
    all_jobs = fetch_all_jobs(profile)

    # 预处理职位
    filtered_jobs = pre_filter_jobs(all_jobs, exclude_list)

    # 排序职位
    ranked_jobs = rank_jobs_with_gpt(filtered_jobs, user_profile)

    return ranked_jobs

with gr.Blocks(css=css) as demo:
    with gr.Row(elem_id="title-container"):
        gr.Markdown("# 🚀 AI Resume Tailor", elem_id="title")
        with gr.Row():
            ats_score_label = gr.Markdown("ATS Score: N/A", elem_id="ats-score")
            audit_verdict_label = gr.Markdown("Audit: N/A", elem_id="audit-verdict")

    # State
    current_md_path = gr.State("")
    jd_signals_state = gr.State({})
    master_content_state = gr.State("")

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
                with gr.Column(scale=2):
                    role_input = gr.Textbox(label="岗位关键词 (逗号分隔)", placeholder="如: CAE Engineer, Data Scientist", lines=2)
                    location_input = gr.Textbox(label="地点 (逗号分隔)", placeholder="如: California, Remote", lines=2)
                    search_btn = gr.Button("🔍 搜索职位", variant="primary", scale=1)
                with gr.Column(scale=3):
                    job_results = gr.JSON(label="职位列表")
            
            search_btn.click(fn=display_ranked_jobs, inputs=[role_input, location_input], outputs=[job_results])

        # ==================== Tab 3: 职位推荐 ====================
        with gr.Tab("🔎 职位推荐"):
            gr.Markdown("## 职位推荐与排序")

            with gr.Row():
                desired_roles_input = gr.Textbox(label="岗位关键词 (逗号分隔)", placeholder="如: NVH Engineer, CAE Engineer")
                locations_input = gr.Textbox(label="地点 (逗号分隔)", placeholder="如: California, Remote")

            user_profile_input = gr.Textbox(
                label="用户画像",
                placeholder="请输入您的专业背景和技能，例如: Senior CAE Engineer with 15+ years of experience...",
                lines=5
            )

            search_button = gr.Button("搜索并排序职位")
            job_results_output = gr.JSON(label="排序后的职位列表")

            def on_search(desired_roles, locations, user_profile):
                return display_ranked_jobs(desired_roles, locations, user_profile)

            search_button.click(
                fn=on_search,
                inputs=[desired_roles_input, locations_input, user_profile_input],
                outputs=[job_results_output]
            )

if __name__ == "__main__":
    demo.launch(inbrowser=True, theme=gr.themes.Soft(), css=css)
