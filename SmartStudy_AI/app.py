import os, sqlite3, json, re
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
import requests
from dotenv import load_dotenv
load_dotenv()
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-key")
DB = os.path.join(os.path.dirname(__file__), "smartstudy.db")
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
ALLOWED = {"txt", "pdf", "docx"}

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS materials(
            id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT, content TEXT,
            created_at TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS activity(
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, result TEXT,
            score INTEGER, created_at TEXT)""")

def extract_text(path, ext):
    if ext == "txt":
        return open(path, "r", encoding="utf-8", errors="ignore").read()
    if ext == "pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(path)
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as e:
            raise ValueError("Could not read PDF. Try a text-based PDF or upload TXT.")
    if ext == "docx":
        try:
            from docx import Document
            doc = Document(path)
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception:
            raise ValueError("Could not read DOCX file.")
    raise ValueError("Unsupported file type.")

def ask_ai(task, material="", extra=""):
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise RuntimeError("Groq API key is missing. Add GROQ_API_KEY to your .env file.")
    prompt = f"""You are SmartStudy AI, a careful educational assistant.
Use the study material as the main source. If information is absent, say so rather than inventing facts.
TASK: {task}
EXTRA INSTRUCTIONS: {extra}
STUDY MATERIAL:
{material[:18000]}
Return clear, well-structured, student-friendly output."""
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": "llama-3.3-70b-versatile",
              "messages": [{"role": "user", "content": prompt}],
              "temperature": 0.4, "max_tokens": 1800},
        timeout=60
    )
    if response.status_code != 200:
        raise RuntimeError(f"Groq API error ({response.status_code}): {response.text[:300]}")
    return response.json()["choices"][0]["message"]["content"]

def current_material():
    mid = session.get("material_id")
    if not mid:
        return "", "No material selected"
    with db() as con:
        row = con.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
    return (row["content"], row["filename"]) if row else ("", "No material selected")

@app.route("/", methods=["GET"])
def home():
    material, filename = current_material()
    with db() as con:
        activities = con.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 8").fetchall()
        count = con.execute("SELECT COUNT(*) n FROM materials").fetchone()["n"]
    return render_template("index.html", filename=filename, has_material=bool(material),
                           activities=activities, count=count)

@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Choose a study file first.", "error")
        return redirect(url_for("home"))
    filename = secure_filename(file.filename)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        flash("Upload TXT, PDF or DOCX only.", "error")
        return redirect(url_for("home"))
    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(path)
    try:
        content = extract_text(path, ext).strip()
        if not content:
            raise ValueError("No readable text found in this file.")
        with db() as con:
            cur = con.execute("INSERT INTO materials(filename,content,created_at) VALUES(?,?,?)",
                              (filename, content, datetime.now().isoformat(timespec="seconds")))
            session["material_id"] = cur.lastrowid
        flash("Study material uploaded successfully.", "success")
    except Exception as e:
        flash(str(e), "error")
    return redirect(url_for("home"))

@app.route("/use-demo", methods=["POST"])
def use_demo():
    demo = """Artificial Intelligence is the field of computer science that builds systems able to perform tasks that normally require human intelligence. Machine learning is a subset of AI in which models learn patterns from data. Supervised learning uses labelled examples, while unsupervised learning finds patterns in unlabelled data. Deep learning uses multi-layer neural networks and is useful for image recognition, speech processing and language tasks. Natural Language Processing helps computers understand and generate human language. AI systems should be evaluated for accuracy, fairness, privacy and reliability."""
    with db() as con:
        cur = con.execute("INSERT INTO materials(filename,content,created_at) VALUES(?,?,?)",
                          ("demo_ai_notes.txt", demo, datetime.now().isoformat(timespec="seconds")))
        session["material_id"] = cur.lastrowid
    flash("Demo notes loaded. Try the AI tools!", "success")
    return redirect(url_for("home"))

@app.route("/generate/<kind>", methods=["POST"])
def generate(kind):
    material, filename = current_material()
    if not material:
        flash("Upload notes or load demo notes first.", "error")
        return redirect(url_for("home"))
    tasks = {
        "summary": ("Summarize the material into: (1) a 5-line overview, (2) key concepts, (3) important terms with definitions, (4) a short recap.", "Concise revision notes"),
        "quiz": ("Create 5 multiple-choice questions from the material. Give four options A-D and mark the correct answer with a short explanation. Avoid ambiguous questions.", "Practice quiz"),
        "flashcards": ("Create 8 flashcards. Format each as 'Q: ...' followed by 'A: ...'. Keep answers short and factual.", "Flashcards"),
        "planner": ("Create a realistic 3-day study plan based only on the material. Divide each day into focused sessions and include a short revision task.", "3-day study plan"),
        "insights": ("Identify the 5 most important concepts, common areas of confusion, and a suggested revision order. Do not claim to know the student's actual performance.", "Revision intelligence")
    }
    if kind not in tasks:
        return redirect(url_for("home"))
    task, label = tasks[kind]
    try:
        result = ask_ai(task, material)
        with db() as con:
            con.execute("INSERT INTO activity(kind,result,score,created_at) VALUES(?,?,?,?)",
                        (label, result, None, datetime.now().isoformat(timespec="seconds")))
        return render_template("result.html", title=label, result=result, filename=filename)
    except Exception as e:
        flash(str(e), "error")
        return redirect(url_for("home"))

@app.route("/doubt", methods=["POST"])
def doubt():
    material, filename = current_material()
    question = request.form.get("question", "").strip()
    if not question:
        flash("Enter your question.", "error")
        return redirect(url_for("home"))
    try:
        result = ask_ai("Answer the student's question in simple language. Explain step-by-step and give one small example if useful. Be honest if the notes do not contain the answer.",
                        material, "Student question: " + question)
        with db() as con:
            con.execute("INSERT INTO activity(kind,result,score,created_at) VALUES(?,?,?,?)",
                        ("Doubt solver", question + "\n\n" + result, None, datetime.now().isoformat(timespec="seconds")))
        return render_template("result.html", title="AI Doubt Solver", result=result, filename=filename)
    except Exception as e:
        flash(str(e), "error")
        return redirect(url_for("home"))

@app.route("/quiz-check", methods=["POST"])
def quiz_check():
    try:
        score = int(request.form.get("score", "0"))
        total = int(request.form.get("total", "5"))
        score = max(0, min(score, total))
        with db() as con:
            con.execute("INSERT INTO activity(kind,result,score,created_at) VALUES(?,?,?,?)",
                        ("Quiz result", f"{score} out of {total}", score, datetime.now().isoformat(timespec="seconds")))
        flash(f"Quiz score saved: {score}/{total}. Review weak topics using Revision Intelligence.", "success")
    except Exception:
        flash("Could not save quiz score.", "error")
    return redirect(url_for("home"))

@app.route("/history")
def history():
    with db() as con:
        rows = con.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 50").fetchall()
    return render_template("history.html", rows=rows)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
#python program
