# SmartStudy AI

An AI-powered learning assistant built with Flask, Groq API and SQLite.

## Features
- Upload study material in TXT, PDF or DOCX format
- AI notes summarizer
- MCQ quiz generator
- Flashcard creator
- AI doubt solver grounded in uploaded notes
- 3-day study planner
- Revision intelligence
- SQLite activity history and quiz score logging
- Demo notes mode for quick presentation

## Setup (Windows PowerShell)

1. Install Python 3.10+.
2. Open this folder in VS Code.
3. Create and activate a virtual environment:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

4. Install dependencies:

```powershell
pip install -r requirements.txt
```

5. Create `.env` from `.env.example`, then add your Groq API key.
6. In `app.py`, add these two lines after imports (or run with environment variables set):

```python
from dotenv import load_dotenv
load_dotenv()
```

7. Run:

```powershell
python app.py
```

8. Open http://127.0.0.1:5000

## Quick demo
Click **Try demo notes** to load built-in sample notes. AI features still require a valid Groq API key.

## Architecture
Browser (HTML/CSS) -> Flask routes -> Groq Chat Completions API -> Flask response -> SQLite activity log.

## Notes
- Do not commit `.env` or share your API key.
- The AI output should be checked against original course material.
- Scanned/image-only PDFs may need OCR; this starter version extracts selectable PDF text.
