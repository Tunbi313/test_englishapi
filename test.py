import os
import shutil
import re
import json
import io
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
import fitz  # PyMuPDF
import requests
from dotenv import load_dotenv

try:
    import pytesseract
    from PIL import Image
    OCR_AVAILABLE = True
except Exception:
    OCR_AVAILABLE = False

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


@app.get("/")
def read_root():
    return FileResponse("templates_test/index.html")

@app.get("/style.css")
def style():
    return FileResponse("templates_test/style.css")

@app.get("/script.js")
def script():
    return FileResponse("templates_test/script.js")



def extract_text_from_pdf(pdf_path: str) -> str:
    text = ""
    with fitz.open(pdf_path) as doc:
        for page in doc:
            page_text = page.get_text()
            if page_text.strip():
                text += page_text + "\n"
                continue
            if OCR_AVAILABLE:
                try:
                    pix = page.get_pixmap(dpi=200)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = pytesseract.image_to_string(img, lang="eng")
                    if ocr_text:
                        text += ocr_text + "\n"
                except Exception:
                    pass
    return text


# ================= CLEAN =================
def normalize_text(raw):
    text = (
        raw.replace("\r", "")
           .replace("–", "-")
           .replace("…", "...")
           .replace("\u200b", "")
    )
    # Remove page markers like "-- 1 of 2 --" and standalone page numbers
    text = re.sub(r"(?m)^\s*--\s*\d+\s+of\s+\d+\s*--\s*$", "", text)
    text = re.sub(r"(?m)^\s*\d+\s*$", "", text)
    text = text.replace("\n\n\n", "\n\n").strip()
    return text


# ================= PARSE TOEIC =================
def parse_toeic_exam(text):
    text = normalize_text(text)

    result = {
        "standalone_questions": [],
        "passages": []
    }

    passage_pattern = re.compile(
        r"(Questions?\s+(\d+)\s*-\s*(\d+)\s+refer to the following[\s\S]*?\n)([\s\S]*?)(?=\n\d+\.(?!\d)|\nQuestions?\s+\d+|\Z)",
        re.IGNORECASE
    )

    def clean_passage_content(passage_text: str) -> str:
        cleaned = re.sub(
            r"(?m)^\s*(?:\(\s*[ABCD]\s*\)|[ABCD][\.\)])\s*.*\n?",
            "",
            passage_text
        )
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    passages = []
    passages_raw = []
    passage_spans = []
    for m in passage_pattern.finditer(text):
        header = m.group(1).strip()
        start = int(m.group(2))
        end = int(m.group(3))
        passage_text = m.group(4).strip()
        cleaned_passage = clean_passage_content(passage_text)

        passages.append({
            "range": f"{start}-{end}",
            "header": header,
            "content": cleaned_passage,
            "questions": []
        })
        passages_raw.append(passage_text)
        passage_spans.append((m.start(), m.end()))

    def extract_passage_blank_questions(passage_text: str):
        blanks = []
        matches = list(re.finditer(r"\(\s*(\d+)\s*\)", passage_text))
        for i, m in enumerate(matches):
            num = int(m.group(1))
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(passage_text)
            segment = passage_text[start:end]

            option_matches = re.findall(
                r"\(\s*([ABCD])\s*\)\s*([^\n]+)",
                segment
            )
            if len(option_matches) < 4:
                continue

            options = {k: v.strip() for k, v in option_matches[:4]}

            # Extract sentence around the blank, stopping before options
            opt_search = re.search(r"\(\s*A\s*\)", segment)
            context_end = start + (opt_search.start() if opt_search else min(200, len(segment)))

            boundary_candidates = [
                passage_text.rfind("\n", 0, m.start()),
                passage_text.rfind(". ", 0, m.start()),
                passage_text.rfind("? ", 0, m.start()),
                passage_text.rfind("! ", 0, m.start()),
            ]
            boundary = max(boundary_candidates)
            if boundary == -1:
                context_start = max(0, m.start() - 200)
            else:
                # Move past boundary token
                context_start = boundary + (1 if passage_text[boundary] == "\n" else 2)

            question_text = passage_text[context_start:context_end].strip()
            question_text = re.sub(
                rf"[.\u2026]*\(\s*{num}\s*\)[.\u2026]*",
                "____",
                question_text
            )
            question_text = re.sub(r"\s+", " ", question_text).strip()

            blanks.append({
                "number": num,
                "question": question_text,
                "options": options,
                "passage": clean_passage_content(passage_text)
            })

        return blanks

    def strip_section_headers(value: str) -> str:
        if not value:
            return value
        value = re.sub(r"\s+", " ", value).strip()
        split_point = re.search(
            r"\s*(PART\s*\d+|Directions:|Questions?\s+\d+)",
            value,
            re.IGNORECASE
        )
        if split_point:
            return value[:split_point.start()].strip()
        return value

    def trim_to_last_period(value: str) -> str:
        if not value:
            return value
        value = value.strip()
        last_dot = value.rfind(".")
        if last_dot == -1:
            return value
        return value[: last_dot + 1].strip()

    # ---------- QUESTIONS ----------
    question_pattern = re.compile(
        r"(\d+)\.(?!\d)\s*([\s\S]*?)\n\s*(?:A\.|A\)|\(\s*A\s*\))\s*(.*?)\n\s*(?:B\.|B\)|\(\s*B\s*\))\s*(.*?)\n\s*(?:C\.|C\)|\(\s*C\s*\))\s*(.*?)\n\s*(?:D\.|D\)|\(\s*D\s*\))\s*(.*?)(?=\n\d+\.(?!\d)|\nQuestions|\Z)",
        re.DOTALL
    )

    all_questions = []
    # Remove passage blocks to avoid false question matches inside passages
    if passage_spans:
        cleaned_parts = []
        last_idx = 0
        for start, end in passage_spans:
            if start > last_idx:
                cleaned_parts.append(text[last_idx:start])
            cleaned_parts.append("\n")
            last_idx = end
        if last_idx < len(text):
            cleaned_parts.append(text[last_idx:])
        cleaned_text = "".join(cleaned_parts)
    else:
        cleaned_text = text

    seen_numbers = set()
    for m in question_pattern.finditer(cleaned_text):
        number = int(m.group(1))
        if number in seen_numbers:
            continue
        raw_question = m.group(2).strip()
        if re.search(r"\n\s*\d+\.\s", raw_question):
            continue
        question = strip_section_headers(raw_question)
        options = {
            "A": strip_section_headers(m.group(3)),
            "B": strip_section_headers(m.group(4)),
            "C": strip_section_headers(m.group(5)),
            "D": strip_section_headers(m.group(6))
        }

        all_questions.append({
            "number": number,
            "question": question,
            "options": options,
            "passage": None
        })
        seen_numbers.add(number)

    # ---------- GẮN CÂU HỎI TRONG PASSAGE ----------
    passage_question_numbers = set()
    for idx, p in enumerate(passages):
        raw_passage = passages_raw[idx]
        blank_questions = extract_passage_blank_questions(raw_passage)
        for q in blank_questions:
            passage_question_numbers.add(q["number"])
            p["questions"].append(q)

    # ---------- GẮN CÂU HỎI VÀO PASSAGE ----------
    

    for q in all_questions:
        if q["number"] in passage_question_numbers:
            continue
        assigned = False
        for p in passages:
            start, end = map(int, p["range"].split("-"))
            if start <= q["number"] <= end:
                q["passage"] = p["content"]
                p["questions"].append(q)
                assigned = True
                break
        if not assigned:
            result["standalone_questions"].append(q)

    # ---------- TRIM D OPTION AT LAST QUESTION ----------
    all_collected_questions = []
    for p in passages:
        all_collected_questions.extend(p["questions"])
    all_collected_questions.extend(result["standalone_questions"])

    if all_collected_questions:
        max_number = max(q["number"] for q in all_collected_questions)
        for q in all_collected_questions:
            if q["number"] == max_number:
                q["options"]["D"] = trim_to_last_period(q["options"].get("D", ""))

    result["passages"] = passages
    return result


# ================= AI: GIẢI 1 CÂU =================
def analyze_question_with_ai(question, options, passage=None):
    if passage:
        prompt = f"""
Bạn là giáo viên TOEIC.

Dưới đây là một bài đọc và một câu hỏi.
Hãy chọn đáp án đúng và giải thích bằng tiếng Việt(chỉ đc phép giải thích Tiếng Việt).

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


# ================= API =================
@app.post("/upload-pdf")
async def upload_pdf(file: UploadFile = File(...)):
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    text = extract_text_from_pdf(file_path)
    parsed = parse_toeic_exam(text)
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
