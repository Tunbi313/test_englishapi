const uploadBtn = document.getElementById("uploadBtn");
const pdfInput = document.getElementById("pdfInput");
const examContainer = document.getElementById("examContainer");
const loading = document.getElementById("loading");

uploadBtn.addEventListener("click", async () => {
  const file = pdfInput.files[0];
  if (!file) {
    alert("Vui lòng chọn file PDF!");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  loading.classList.remove("hidden");
  examContainer.innerHTML = "";

  try {
    const response = await fetch("/upload-pdf", {
      method: "POST",
      body: formData
    });

    const data = await response.json();
    loading.classList.add("hidden");

    if (data.error) {
      examContainer.innerText = "❌ Lỗi AI: " + data.error;
      console.error(data.raw);
      return;
    }

    renderExam(data);
  } catch (err) {
    loading.classList.add("hidden");
    alert("Lỗi khi upload file!");
    console.error(err);
  }
});



function renderExam(exam) {
  exam.passages.forEach(passage => {
    renderPassage(passage.range, passage.content);
    passage.questions.forEach(q => {
      renderQuestion(q.number, q.question, q.options, passage.content);
    });
  });

  exam.standalone_questions.forEach(q => {
    renderQuestion(q.number, q.question, q.options, null);
  });
}


function renderPassage(range, content) {
  const box = document.createElement("div");
  box.className = "passage-box";

  const title = document.createElement("div");
  title.className = "passage-title";
  title.innerText = `📄 Bài đọc (Câu ${range})`;

  const text = document.createElement("div");
  text.innerText = content;

  box.appendChild(title);
  box.appendChild(text);
  examContainer.appendChild(box);
}

function renderQuestion(number, question, options, passage = null) {
  const box = document.createElement("div");
  box.className = "question-box";

  const questionText = document.createElement("div");
  questionText.className = "question-text";
  questionText.innerText = `${number}. ${question}`;

  const optionA = document.createElement("div");
  optionA.className = "option";
  optionA.innerText = `A. ${options.A}`;

  const optionB = document.createElement("div");
  optionB.className = "option";
  optionB.innerText = `B. ${options.B}`;

  const optionC = document.createElement("div");
  optionC.className = "option";
  optionC.innerText = `C. ${options.C}`;

  const optionD = document.createElement("div");
  optionD.className = "option";
  optionD.innerText = `D. ${options.D}`;

  const button = document.createElement("button");
  button.innerText = "Xem đáp án";

  const answerSection = document.createElement("div");
  answerSection.className = "answer-section hidden";

  button.onclick = async () => {
    button.disabled = true;
    button.innerText = "Đang phân tích...";

    try {
      const res = await fetch("/analyze-question", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          question: question,
          options: options,
          passage: passage
        })
      });

      const result = await res.json();
      answerSection.classList.remove("hidden");
      answerSection.innerHTML = formatAnswer(result.result);
    } catch (err) {
      answerSection.classList.remove("hidden");
      answerSection.innerText = "❌ Lỗi khi gọi AI.";
      console.error(err);
    }

    button.innerText = "Đã có đáp án";
  };

  box.appendChild(questionText);
  box.appendChild(optionA);
  box.appendChild(optionB);
  box.appendChild(optionC);
  box.appendChild(optionD);
  box.appendChild(button);
  box.appendChild(answerSection);

  examContainer.appendChild(box);
}


function formatAnswer(rawText) {
  try {
    const jsonMatch = rawText.match(/\{[\s\S]*\}/);
    if (!jsonMatch) return rawText;

    const data = JSON.parse(jsonMatch[0]);
    return `
      <strong>Đáp án đúng:</strong> ${data.correct_answer}<br/>
      <strong>Giải thích:</strong> ${data.explanation}
    `;
  } catch (e) {
    return rawText;
  }
}
