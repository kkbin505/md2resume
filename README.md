# AI-Powered Resume Tailor

A professional tool designed to tailor technical resumes to specific Job Descriptions (JD) while maintaining a high-density, single-page A4 format. It uses OpenAI's GPT models to re-evaluate and re-frame your experience to match the employer's needs.

## Features

- **Strategic Tailoring**: Not just keyword stuffing. The AI understands your background and bridges it to the JD (e.g., vibration analysis in automotive -> stability in UAVs).
- **One-Page Optimization**: Automatically generates a compact PDF with professional margins and spacing.
- **QR Code Integration**: Embed a custom QR code (e.g., to your portfolio or LinkedIn) in the top-right corner.
- **Interactive Mode**: Refine specific sections of your resume by providing your own "thoughts" or directions to the AI.
- **Preview & Edit**: A dedicated GUI for editing the tailored Markdown and previewing the result before generating the final PDF.
- **Privacy Focus**: Personal profiles and API keys are stored in `input/` and `.env`, both of which are excluded from version control.

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/kkbin505/md2resume.git
   cd md2resume
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Set up environment variables:
   Create a `.env` file in the root directory and add your OpenAI API key:
   ```env
   OPENAI_API_KEY=your_api_key_here
   OPENAI_BASE_URL=https://api.openai.com/v1  # Optional
   MODEL_NAME=gpt-4o                        # Optional
   ```

## Usage

### GUI Mode (Recommended)
Run the Gradio-based interface for the best experience:
```bash
python app_gui.py
```
This allows you to upload files, select sections to focus on, edit the result, and preview the PDF layout.

### CLI Mode

#### Normal Tailoring:
Place your resume as `input/master_resume.md` and the JD as `input/job_description.txt`.
```bash
python tailor_resume.py
```

#### Interactive Tailoring:
```bash
python tailor_resume.py -i
```

#### Direct PDF Conversion:
Convert an existing tailored markdown file directly to PDF:
```bash
python tailor_resume.py output/resume_Company.md
```

## Customization

To personalize the tool, follow these steps:

1. **Master Resume**: Copy `input/master_resume.md.example` to `input/master_resume.md` and fill in your details.
2. **Configuration**: Copy `input/config.json.example` to `input/config.json` and update the values:
  ```json
  {
    "qr_url": "https://your-portfolio.net",
    "candidate_profile": "Your 1-sentence professional summary.",
    "tailoring_guidance": "Specific instructions on which experiences to emphasize."
  }
  ```

*Note: All files in `input/` (except `.example` files) are git-ignored to protect your personal data.*

## License

MIT License