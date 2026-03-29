# 🚀 AI-Powered Resume Tailor: Multi-Engine Strategic Optimization

A professional, high-impact tool for mechanical and technical engineers to strategically tailor resumes to specific Job Descriptions (JD). Unlike simple keyword stuffers, this system uses a multi-layered engine architecture to ensure your experience is re-framed with seniority and accuracy while maintaining a rock-solid, single-page A4 layout.

## ✨ Key Features

- **🤖 Claude API Backend (Anthropic)**:
  - Fully migrated from OpenAI to **Anthropic Claude** — supports `claude-haiku-4-5` for fast extraction and `claude-sonnet-4-6` for high-quality rewrite and audit.
  - **Intelligent Multi-Model Routing**: Each task type (extraction, rewrite, ATS, audit) is automatically dispatched to the most cost-effective model via `pick_model()`.
  - **Automatic Fallback**: If the primary model is unavailable, the system transparently retries with a stable fallback version (e.g., `claude-3-5-haiku-20241022`).

- **🧠 Keyword Ontology Engine (Anti-Hallucination)**:
  - Powered by `Keyword.json` — a structured ontology of engineering synonyms and canonical skill terms.
  - `KeywordRegularizer` maps variant phrasings (e.g., `vibration analysis` → `NVH`) to their canonical form, enabling accurate cross-matching between resume and JD without introducing fabricated content.
  - Only **authorized synonym substitutions** (verified via the ontology) are passed to the rewrite engine — all other missing skills are flagged as `[HINT]` and never auto-injected.

- **🎯 Multi-Engine Architecture**:
  - **Extraction Engine** (Haiku): Cross-analyzes Master Resume and JD to produce structured hiring signals (`role_title`, `seniority`, `must_have_keywords`, `tools`, etc.).
  - **ATS Matching Engine** (Deterministic Rules): Provides a transparent, weighted score (0–100) based on ontology-normalized keyword matching. Includes a pre-check warning if score < 40%.
  - **Optimization Engine**: Builds `authorized_synonyms` (safe to use) and `rewrite_suggestions` (hints only) for the rewrite step.
  - **Rewrite Engine** (Sonnet): Performs keyword emphasis and minor ATS optimization under strict anti-hallucination constraints.
  - **Audit Engine** (Sonnet): Final pass to detect hallucinations, factual inconsistencies, tonal drift, and formatting issues.

- **🛡️ Robust JSON Parsing**:
  - `extract_json_from_text()` handles LLM responses wrapped in markdown code fences (` ```json ... ``` `), with multi-strategy fallback (direct parse → regex extraction → error report).

- **🖥️ Premium GUI (Gradio)**:
  - **Side-by-Side Layout**: Job Description and resume displayed in parallel for easy comparison.
  - **Real-time ATS Scoring**: Score updates instantly as resume text changes.
  - **Keyword Highlighting**: JD must-have keywords are highlighted in the rendered preview.
  - **Audit Feedback Panel**: View suggestions and warnings from the AI Audit layer before exporting.
  - **Dark Theme & Text Wrapping**: Comfortable, professional editing environment.

- **📄 Professional PDF Engine**: Generates a compact, high-density A4 resume with **QR Code integration** for portfolios or LinkedIn. Uses custom CSS with `Inter` and `JetBrains Mono` for a sharp typographic layout.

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
   ANTHROPIC_API_KEY=your_anthropic_api_key_here
   ```
   > **Note**: The system no longer uses OpenAI. Set `ANTHROPIC_API_KEY` instead of `OPENAI_API_KEY`.

## 🚀 Usage

### 🎨 GUI Mode (Highly Recommended)
Experience the full workflow including real-time editing, ATS scoring, and audit reports:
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
- `Keyword.json`: Engineering skills ontology for semantic ATS matching.
- `keyword_regularizer.py`: Standalone module for keyword normalization and synonym mapping.

## 🏗️ Architecture Overview

```
JD Input
   │
   ▼
[Extraction Engine]  ──→  JD Signals (JSON)
                                │
                     [ATS Matching Engine]  ──→  Score (0-100)
                                │
                     [Optimization Engine] ──→  Authorized Synonyms + Hints
                                │
                     [Rewrite Engine]      ──→  Tailored Resume (MD)
                                │
                     [Audit Engine]        ──→  Hallucination Report
                                │
                     [PDF Engine]          ──→  A4 PDF with QR Code
```

## 🛡️ Privacy & Security
- **No PII Leaks**: Any files in `input/` that are not `.example` are ignored. Always use the `.example` templates for non-sensitive documentation.
- **No API Keys in Code**: The system uses `.env` for key management.

## ⚖️ License
MIT License