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

    prompt = f"""
Role: You are an expert Technical Career Strategist and Resume Optimizer.

Task: Tailor my Markdown resume to the provided Job Description (JD).

Strategic Guidelines:

Bridge the Skills: Don't just list my auto experience; frame it as a strength for this JD. (e.g., if the JD is for UAVs, frame my NVH expertise as 'advanced structural dynamics and vibration control for aerial platforms').

Keyword Optimization: Naturally integrate the 5-10 most critical technical keywords from the JD (e.g., "cae-test correlation", "tire modeling", "fatigue analysis").

Bold: High light the keywords in the resume regarding the job description.

Avoid Over-engineering: Do NOT invent experiences. Use my existing projects: SimpleTx (Open source RC), Gyroflow Data Plot, and my MaxLinear Capstone to prove my modern tech stack.

Tone & Style: Maintain a Senior Expert tone. Use strong action verbs (Spearheaded, Optimized, Engineered). Keep the "NVIDIA-style" minimalist Markdown format.

6. **Output Format**: Return ONLY the Markdown content.
   Do NOT include YAML headers, CSS, or markdown code blocks (```).
   Start directly with `# Your Name`.

Tailored resume should remain in single A4 page.
"""

    if focus_section and user_thoughts:
        prompt += f"\n\nSPECIAL FOCUS (User's Thought):\nIn the section '{focus_section}', please incorporate these specific thoughts: {user_thoughts}\n"

    prompt += f"\n职位描述：\n{job_description}\n\n我的简历：\n{master_resume}\n"

    print(f"Calling OpenAI API ({model})...")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a professional resume writer specializing in high-density, one-page technical resumes."},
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
    html_content = markdown.markdown(cleaned_md, extensions=['extra', 'smarty'])
    
    # Get QR code URL
    qr_url = "https://jackli.net"
    qr_url_path = os.path.join('input', 'qr_url.txt')
    if os.path.exists(qr_url_path):
        with open(qr_url_path, 'r', encoding='utf-8') as f:
            qr_url = f.read().strip()
    
    qr_code_base64 = generate_qr_code(qr_url)
    
    # Restore the previous tight A4 layout with centered header
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            @page {{
                margin: 0.4in 0.5in;
                size: A4;
            }}
            body {{
                font-family: 'Helvetica', 'Arial', sans-serif;
                font-size: 10pt;
                line-height: 1.25;
                color: #333;
                margin: 0;
                padding: 0;
            }}
            h1 {{ 
                text-align: center; 
                font-size: 18pt;
                margin: 0 0 1px 0;
                color: #2c3e50; 
                line-height: 1.1;
                /* Name usually is at the very top */
            }}
            /* Specific Job Title / Subheading */
            body > p:first-of-type {{
                text-align: center;
                font-weight: bold;
                font-size: 10.5pt;
                margin: 0 0 2px 0;
                color: #000;
            }}
            /* Contact Info Line */
            body > p:nth-of-type(2) {{
                text-align: center;
                font-size: 8.5pt;
                margin: 0 0 6px 0;
                color: #555;
            }}
            h2 {{ 
                font-size: 11pt;
                color: #2c3e50; 
                border-bottom: 1px solid #2c3e50; 
                margin: 8px 0 3px 0;
                padding-bottom: 2px;
                text-transform: uppercase;
                clear: both;
            }}
            h3 {{ 
                font-size: 10pt;
                margin: 5px 0 2px 0;
                color: #34495e; 
                display: flex;
                justify-content: space-between;
            }}
            p {{
                margin: 2px 0;
            }}
            ul {{ 
                padding-left: 15px; 
                margin: 2px 0;
            }}
            li {{ 
                margin-bottom: 1px; 
            }}
            strong {{ color: #000; }}
            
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
    <body>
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
