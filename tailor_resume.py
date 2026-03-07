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

# Load environment variables
load_dotenv()

def tailor_resume(master_resume_path, job_description_path, output_md_path, focus_section=None, user_thoughts=None):
    print(f"Reading {master_resume_path} and {job_description_path}...")
    
    with open(master_resume_path, 'r', encoding='utf-8') as f:
        master_resume = f.read()
        
    with open(job_description_path, 'r', encoding='utf-8') as f:
        job_description = f.read()

    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )

    model = os.getenv("MODEL_NAME", "gpt-4o")

    system_message = (
        "You are an elite Silicon Valley Technical Career Coach and Resume Strategist. "
        "Your expertise lies in translating veteran engineering experience into high-impact, "
        "concise narratives that match specific JD requirements perfectly without losing the 'soul' of the original experience."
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

Task: Tailor the provided Markdown Resume to the Job Description (JD).

STRATEGIC INSTRUCTIONS:
1. **Organic Integration**: If the user provides specific "thoughts" or "focus", do NOT just append them. Weave them naturally into the bullet points or the summary of the relevant section.
2. **Context-Aware Mapping**: Bridge the technical background to the JD requirements.
3. **Keyword Visibility**: Bold the 5-10 most critical technical keywords from the JD when they appear in the resume.
4. **Seniority & Impact**: Maintain a "Senior Expert" tone. Use advanced verbs (Architected, Orchestrated, Synthesized).
5. **Flow over Filling**: Ensure the entire document remains a cohesive narrative. One A4 page maximum.

6. **Markdown Layout**: Use ONLY Standard Markdown. For lists, use ONE item per line starting with `* `. DO NOT pack multiple list items onto a single line with `*` as separators.
7. **Output Format**: Return ONLY the Markdown content. No YAML, no code blocks, no introduction.
"""

    if focus_section and user_thoughts:
        prompt += f"\n\nUSER'S CUSTOM THOUGHTS for section '{focus_section}':\n> {user_thoughts}\n"
        prompt += f"Instruction: Seamlessly integrate the above thoughts into the '{focus_section}' section of the resume. Maintain the flow.\n"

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
                font-family: 'Helvetica', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                font-size: 10.0pt;
                line-height: 1.35;
                color: #000;
                margin: 0;
                padding: 0;
                -webkit-font-smoothing: antialiased;
            }}
            h1 {{
                text-align: center;
                font-family: 'Inter', sans-serif;
                font-weight: 700;
                font-size: 18pt;
                margin: 0 0 -2px 0;
                color: #111;
                letter-spacing: -0.5px;
            }}
            /* Specific Job Title / Subheading */
            body > p:first-of-type {{
                text-align: center;
                font-family: 'JetBrains Mono', monospace;
                font-weight: 500;
                font-size: 10pt;
                text-transform: uppercase;
                letter-spacing: 1px;
                margin: 0 0 2px 0;
                color: #444;
            }}
            /* Contact Info Line */
            body > p:nth-of-type(2) {{
                text-align: center;
                font-size: 8.5pt;
                margin: 0 0 6px 0;
                color: #555;
            }}
            h2 {{ 
                font-family: 'JetBrains Mono', monospace;
                font-weight: 700;
                font-size: 11.5pt;
                color: #111; 
                border-bottom: 2px solid #ccc; 
                margin: 10px 0 4px 0;
                padding-bottom: 1px;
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
                padding-left: 15px; 
                margin: 2px 0;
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
    
    HTML(string=full_html).write_pdf(output_pdf_path, stylesheets=stylesheets)
    print(f"PDF generated: {output_pdf_path}")

def extract_company_name(job_description):
    print("Extracting company name from JD...")
    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    model = os.getenv("MODEL_NAME", "gpt-4o")
    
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

def main():
    parser = argparse.ArgumentParser(description="Tailor resume and generate PDF.")
    parser.add_argument("file", nargs="?", help="Existing markdown file for direct PDF conversion.")
    parser.add_argument("-i", "--interactive", action="store_true", help="Run in interactive mode to focus on specific sections.")
    args = parser.parse_args()

    # If a markdown file is provided as an argument, directly convert it to PDF
    if args.file and args.file.endswith('.md'):
        file_path = args.file
        if os.path.exists(file_path):
            print(f"Direct conversion mode: {file_path}")
            pdf_path = file_path.replace('.md', '.pdf')
            with open(file_path, 'r', encoding='utf-8') as f:
                md_content = f.read()
            convert_to_pdf(md_content, pdf_path)
            sys.exit(0)

    # Define paths for normal mode
    input_dir = 'input'
    output_dir = 'output'
    
    # Use the first .md file in input as master resume if specific name not found
    master_resume_path = os.path.join(input_dir, 'master_resume.md')
    # Use the first .txt file in input as job description if specific name not found
    job_description_path = os.path.join(input_dir, 'job_description.txt')
    
    # Fallback logics...
    if not os.path.exists(job_description_path):
        txt_files = sorted([f for f in os.listdir(input_dir) if f.endswith('.txt')])
        if txt_files:
            job_description_path = os.path.join(input_dir, txt_files[0])
            print(f"Using {job_description_path} as job description.")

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

    try:
        tailored_content = tailor_resume(master_resume_path, job_description_path, output_md_path, focus_section, user_thoughts)
        convert_to_pdf(tailored_content, output_pdf_path)
        print(f"\nSuccess! Files generated:\n- {output_md_path}\n- {output_pdf_path}")
        print("Done!")
    except Exception as e:
        print(f"Error occurred: {e}")

if __name__ == "__main__":
    main()
