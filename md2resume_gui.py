import os
import re
import gradio as gr
from tailor_resume import (
    tailor_resume, 
    convert_to_pdf, 
    extract_company_name, 
    generate_qr_code, 
    extract_jd_signals, 
    match_ats, 
    optimize_resume, 
    audit_resume
)

import markdown

import json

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
    <div class="resume-preview-container" style="background-color: white; color: #000 !important; padding: 40px; border-radius: 8px; font-family: 'Inter', sans-serif; min-height: 800px; line-height: 1.4;">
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
    candidate_signals = extract_jd_signals(master_content)
    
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
    if not success:
        return md_content, None, output_md_path, ats_display + " ❌ PDF Error: File locked. Close the PDF and try again.", audit_report, jd_signals, master_content
    
    return md_content, output_pdf_path, output_md_path, ats_display, audit_report, jd_signals, master_content

def update_pdf(md_content, md_file_path, jd_signals, master_content):
    if not md_file_path:
        return None, "N/A", "N/A", {}
    
    pdf_path = md_file_path.replace('.md', '.pdf')
    
    # Save the manual edits back to the .md file
    with open(md_file_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    # [Step 1] Re-extract signals from edited markdown
    new_candidate_signals = extract_jd_signals(md_content)
    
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
footer {visibility: hidden}
.gradio-container {
    font-family: 'Inter', -apple-system, sans-serif !important;
}
#title {
    text-align: center;
    margin-bottom: 20px;
    background: linear-gradient(90deg, #2c3e50, #4ca1af);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.full-height {
    height: 600px !important;
}
"""

with gr.Blocks() as demo:
    gr.Markdown("# 🚀 AI Resume Tailor", elem_id="title")
    gr.Markdown("Tailor your resume, then manually edit the result before final PDF generation.")
    
    # State to keep track of technical signals for re-scoring
    current_md_path = gr.State("")
    jd_signals_state = gr.State({})
    master_content_state = gr.State("")

    with gr.Row():
        with gr.Column(scale=1):
            master_input = gr.File(label="📄 Master Resume (Markdown)", file_types=[".md"])
            jd_input = gr.File(label="📝 Job Description (Text)", file_types=[".txt"])
            
            section_dropdown = gr.Dropdown(
                choices=["General/Full Resume"], 
                label="🎯 Section to Focus On", 
                value="General/Full Resume"
            )
            
            master_input.change(get_sections, inputs=[master_input], outputs=[section_dropdown])
            
            thoughts_input = gr.Textbox(
                label="💡 Your Specific Thoughts", 
                placeholder="e.g. Highlight my automation experience...",
                lines=3
            )
            
            run_btn = gr.Button("✨ AI Tailor (Initial)", variant="primary")
            
        with gr.Column(scale=2):
            with gr.Tabs():
                with gr.Tab("✏️ Edit Markdown"):
                    md_editor = gr.Code(
                        label="", 
                        language="markdown", 
                        interactive=True,
                        lines=25
                    )
                with gr.Tab("👁️ Preview Effect"):
                    md_preview = gr.HTML(label="Rendered Preview")
            
            with gr.Row():
                update_btn = gr.Button("🔄 Update & Generate PDF", variant="secondary")
                pdf_output = gr.File(label="📥 Final PDF")
            
            with gr.Group():
                gr.Markdown("### 📊 Engine Analysis")
                ats_score_label = gr.Markdown("Initial ATS Score: N/A")
                audit_verdict_label = gr.Markdown("Final Audit: N/A")
                with gr.Accordion("🔍 Detailed Audit Report", open=False):
                    audit_json_display = gr.JSON(label="Audit Items")

    # Update both editor and preview on initial run
    def initial_run(*args):
        md, pdf, path, ats_info, audit_info, jd_sigs, master_txt = process_resume(*args)
        preview_html = render_preview(md)
        verdict = audit_info.get("final_verdict", "N/A").upper()
        verdict_color = "green" if verdict == "PASS" else "orange" if verdict == "PASS_WITH_WARNINGS" else "red"
        audit_md = f"Final Audit: <span style='color:{verdict_color}; font-weight:bold;'>{verdict}</span>"
        
        return md, preview_html, pdf, path, ats_info, audit_md, audit_info, jd_sigs, master_txt

    run_btn.click(
        fn=initial_run,
        inputs=[master_input, jd_input, section_dropdown, thoughts_input],
        outputs=[md_editor, md_preview, pdf_output, current_md_path, ats_score_label, audit_verdict_label, audit_json_display, jd_signals_state, master_content_state]
    )

    # Sync editor with preview when editing
    md_editor.change(fn=render_preview, inputs=[md_editor], outputs=[md_preview])

    update_btn.click(
        fn=update_pdf,
        inputs=[md_editor, current_md_path, jd_signals_state, master_content_state],
        outputs=[pdf_output, ats_score_label, audit_verdict_label, audit_json_display, md_preview]
    )

if __name__ == "__main__":
    demo.launch(inbrowser=True, theme=gr.themes.Soft(), css=css)
