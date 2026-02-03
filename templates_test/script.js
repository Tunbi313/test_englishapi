document.addEventListener("DOMContentLoaded", () => {
    const uploadBtn = document.getElementById("uploadBtn");
    const pdfInput = document.getElementById("pdfInput");
    const output = document.getElementById("output");
    const loading = document.getElementById("loading");
  
    uploadBtn.onclick = async () => {
      const file = pdfInput.files[0];
      if (!file) {
        alert("Chọn file PDF trước!");
        return;
      }
  
      const formData = new FormData();
      formData.append("file", file);
  
      loading.classList.remove("hidden");
      output.innerHTML = "";
  
      try {
        const res = await fetch("/upload-pdf", {
          method: "POST",
          body: formData
        });
  
        const data = await res.json();
        loading.classList.add("hidden");
  
        if (!data) {
          output.textContent = "❌ Không có dữ liệu.";
          return;
        }
  
        renderExam(data);
      } catch (e) {
        loading.classList.add("hidden");
        alert("❌ Lỗi upload!");
        console.error(e);
      }
    };
  
    // ================= RENDER TOÀN BỘ ĐỀ =================
    function renderExam(data) {
      output.innerHTML = "";
  
      // ---- CÂU HỎI ĐƠN ----
      if (data.standalone_questions && data.standalone_questions.length > 0) {
        const title = document.createElement("div");
        title.className = "section-title";
        title.textContent = "Câu hỏi đơn";
        output.appendChild(title);
  
        data.standalone_questions.forEach(q => {
          output.appendChild(renderQuestion(q));
        });
      }
  
      // ---- BÀI ĐỌC ----
      if (data.passages && data.passages.length > 0) {
        const title = document.createElement("div");
        title.className = "section-title";
        title.textContent = "Bài đọc";
        output.appendChild(title);
  
        data.passages.forEach(p => {
          const passageBox = document.createElement("div");
          passageBox.className = "passage-box";
          passageBox.innerHTML = `<strong>${p.header || "Questions " + p.range}</strong>\n\n${p.content}`;
          output.appendChild(passageBox);
  
          p.questions.forEach(q => {
            output.appendChild(renderQuestion(q, p.content));
          });
        });
      }
    }
  
    // ================= RENDER 1 CÂU =================
    function renderQuestion(q, passage = null) {
      const box = document.createElement("div");
      box.className = "question-box";
  
      const qText = document.createElement("div");
      qText.className = "question-text";
      qText.textContent = `${q.number}. ${q.question}`;
  
      const list = document.createElement("ul");
      list.className = "options";
      list.innerHTML = `
        <li>A. ${q.options.A}</li>
        <li>B. ${q.options.B}</li>
        <li>C. ${q.options.C}</li>
        <li>D. ${q.options.D}</li>
      `;
  
      const explainBtn = document.createElement("button");
      explainBtn.className = "explain-btn";
      explainBtn.textContent = "Giải thích ";
  
      const explanationBox = document.createElement("div");
      explanationBox.className = "explanation hidden";
  
      explainBtn.onclick = async () => {
        explainBtn.disabled = true;
        explainBtn.textContent = "Đang phân tích...";
  
        try {
          const res = await fetch("/analyze-question", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              question: q.question,
              options: q.options,
              passage: passage
            })
          });
  
          const data = await res.json();
          explainBtn.disabled = false;
          explainBtn.textContent = "Giải thích bằng AI";
  
          explanationBox.classList.remove("hidden");
          explanationBox.textContent = formatAnswer(data.result) || "Không có giải thích.";
        } catch (e) {
          explainBtn.disabled = false;
          explainBtn.textContent = "Giải thích bằng AI";
          explanationBox.classList.remove("hidden");
          explanationBox.textContent = "Lỗi khi gọi AI.";
          console.error(e);
        }
      };
  
      box.appendChild(qText);
      box.appendChild(list);
      box.appendChild(explainBtn);
      box.appendChild(explanationBox);
  
      return box;
    }

    function formatAnswer(rawText) {
      try {
        const jsonMatch = rawText.match(/\{[\s\S]*\}/);
        if (!jsonMatch) return rawText;
        const data = JSON.parse(jsonMatch[0]);
        return `
          Đáp án đúng: ${data.correct_answer}\n
          Giải thích: ${data.explanation}
        `;
      } catch (e) {
        return rawText;
      }
    }
  });
  