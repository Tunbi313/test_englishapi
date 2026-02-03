import os
import shutil
import json
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
import fitz  # PyMuPDF
import requests
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ================== Serve frontend ==================
@app.get("/")
def read_root():
    return FileResponse("static/index.html")

@app.get("/style.css")
def style():
    return FileResponse("static/style.css")

@app.get("/script.js")
def script():
    return FileResponse("static/script.js")


# ================== PDF → TEXT ==================
def extract_text_from_pdf(pdf_path: str) -> str:
    text = ""
    with fitz.open(pdf_path) as doc:
        for page in doc:
            text += page.get_text() + "\n"
    return text


# ================== AI: Chuẩn hóa đề ==================
def parse_exam_with_ai(text: str) -> dict:
    prompt = f"""
Bạn là chuyên gia xử lý đề thi TOEIC/IELTS.

Hãy đọc toàn bộ nội dung đề sau và trả về JSON chuẩn theo cấu trúc sau:

{{
  "passages": [
    {{
      "range": "56-59",
      "content": "nội dung bài đọc",
      "questions": [
        {{
          "number": 56,
          "question": "nội dung câu hỏi",
          "options": {{
            "A": "...",
            "B": "...",
            "C": "...",
            "D": "..."
          }}
        }}
      ]
    }}
  ],
  "standalone_questions": [
    {{
      "number": 1,
      "question": "...",
      "options": {{
        "A": "...",
        "B": "...",
        "C": "...",
        "D": "..."
      }}
    }}
  ]
}}

Chỉ trả về JSON hợp lệ. Không thêm markdown, không giải thích.

=== NỘI DUNG ĐỀ ===
{text}
"""

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "arcee-ai/trinity-large-preview:free",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 3000,
        "temperature": 0
    }

    res = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers=headers,
        json=payload,
        timeout=60
    )

    data = res.json()
    raw = data["choices"][0]["message"]["content"]

    # Parse JSON an toàn
    try:
        return json.loads(raw)
    except Exception:
        return {"error": "AI returned invalid JSON", "raw": raw}


# ================== AI: Phân tích 1 câu ==================
def analyze_question_with_ai(question, options, passage=None):
    if passage:
        prompt = f"""
Bạn là giáo viên TOEIC.

Dưới đây là một bài đọc và một câu hỏi.
Hãy chọn đáp án đúng và giải thích bằng tiếng Việt.

Chỉ trả về JSON đúng định dạng:
{{
  "correct_answer": "A/B/C/D",
  "explanation": "..."
}}

=== BÀI ĐỌC ===
{passage}

=== CÂU HỎI ===
{question}

=== ĐÁP ÁN ===
A. {options['A']}
B. {options['B']}
C. {options['C']}
D. {options['D']}
"""
    else:
        prompt = f"""
Bạn là giáo viên tiếng Anh.

Chọn đáp án đúng và giải thích bằng tiếng Việt.

Chỉ trả về JSON đúng định dạng:
{{
  "correct_answer": "A/B/C/D",
  "explanation": "..."
}}

Question:
{question}

Options:
A. {options['A']}
B. {options['B']}
C. {options['C']}
D. {options['D']}
"""

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "arcee-ai/trinity-large-preview:free",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 400,
        "temperature": 0.2
    }

    res = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers=headers,
        json=payload,
        timeout=30
    )

    data = res.json()
    return data["choices"][0]["message"]["content"]


# ================== API ==================
@app.post("/upload-pdf")
async def upload_pdf(file: UploadFile = File(...)):
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    text = extract_text_from_pdf(file_path)
    parsed = parse_exam_with_ai(text)
    return JSONResponse(content=parsed)


@app.post("/analyze-question")
async def analyze_question(payload: dict):
    question = payload.get("question")
    options = payload.get("options")
    passage = payload.get("passage")

    if not question or not options:
        return JSONResponse(content={"error": "Missing data"}, status_code=400)

    result = analyze_question_with_ai(question, options, passage)
    return JSONResponse(content={"result": result})
