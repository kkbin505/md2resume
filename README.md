# 🚀 AI-Powered Resume Tailor: Multi-Engine Strategic Optimization

A professional, high-impact tool for mechanical and technical engineers to strategically tailor resumes to specific Job Descriptions (JD). Unlike simple keyword stuffers, this system uses a multi-layered engine architecture to ensure your experience is re-framed with seniority and accuracy while maintaining a rock-solid, single-page A4 layout.

## ✨ Key Features

- **🎯 Multi-Engine Architecture**:
  - **Extraction Engine (GPT-4o-mini)**: Performs cross-analysis of your Master Resume and the JD.
  - **ATS Matching Engine (Deterministic Rules)**: Provides a transparent, weighted score (0-100) based on critical skills and tools.
  - **Optimization Engine**: Recommends missing keywords and "strategic synonyms" (e.g., mapping vibration analysis to UAV stability).
  - **Audit Engine (LLM-based)**: A final pass to detect hallucinations, factual inconsistencies, or readability issues.
- **🖥️ Premium GUI (Gradio)**:
  - **Real-time Preview**: Markdown-to-HTML rendering that mirrors the final PDF's layout.
  - **Live Scoring**: See your ATS score update instantly as you edit.
  - **Audit Feedback**: View suggestions and warnings from the AI Audit layer before you export.
- **📄 Professional PDF Engine**: Generates a compact, high-density A4 resume with **QR Code integration** for portfolios or LinkedIn.
- **🔒 Privacy by Design**: All personal resumes and tailored outputs are kept in `input/` and `output/` folders, which are strictly ignored by git to prevent accidental exposure of PII.

## 🛠️ Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/kkbin505/md2resume.git
   cd md2resume
   ```

2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
   *Note: [WeasyPrint](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation) may require additional system libraries for PDF rendering (Gtk, Pango, etc.).*

3. Set up environment variables:
   Create a `.env` file in the root directory:
   ```env
   OPENAI_API_KEY=your_api_key_here
   OPENAI_BASE_URL=https://api.openai.com/v1  # Optional
   MODEL_NAME=gpt-4o                        # Recommended for rewrite
   ```

## 🚀 Usage

### 🎨 GUI Mode (Highly Recommended)
Experience the full workflow including real-time editing and audit reports:
```bash
python md2resume_gui.py
```

### ⌨️ CLI Mode
1. **Normal Tailoring**:
   Place your resume at `input/master_resume.md` and the JD at `input/job_description.txt`.
   ```bash
   python tailor_resume.py
   ```
2. **Interactive Mode**:
   Focus AI attention on specific resume sections (e.g., 'Core Experience').
   ```bash
   python tailor_resume.py -i
   ```
3. **Direct PDF Conversion**:
   Convert an existing markdown file to the professional A4 layout:
   ```bash
   python tailor_resume.py output/resume_target.md
   ```

## 📂 Project Organization

- `input/`: Personal resumes, JDs, and `config.json` (Ignored by git).
- `output/`: Generated tailored markdown and final PDFs (Ignored by git).
- `input/master_resume.md`: Your comprehensive engineering background.
- `input/config.json`: Store your QR code URL and candidate profile.

## 🛡️ Privacy & Security
- **No PII Leaks**: Any files in `input/` that are not `.example` are ignored. Always use the `.example` templates for non-sensitive documentation.
- **No API Keys in Code**: The system uses `.env` for key management.

## ⚖️ License
MIT License