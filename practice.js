(() => {
  const root = document.getElementById("practiceApp");
  if (!root) return;

  const attemptId = Number(root.dataset.attemptId);
  const mode = root.dataset.mode; // 'practice' | 'test_mode'
  const stage = document.getElementById("questionStage");
  const paletteEl = document.getElementById("practicePalette");
  const progressText = document.getElementById("practiceProgressText");
  const progressBar = document.getElementById("practiceProgressBar");
  const finishBtn = document.getElementById("finishSessionBtn");

  let questions = [];
  let currentIdx = 0;

  function typeLabel(t) {
    if (t === "single_mcq") return "Single Correct MCQ";
    if (t === "multi_mcq") return "Multiple Correct MCQ";
    return "Numerical Answer";
  }

  function diffBadge(d) {
    if (d === "Easy") return "badge-easy";
    if (d === "Medium") return "badge-medium";
    return "badge-hard";
  }

  function getSelectedArray(q) {
    if (!q.selected_answer) return [];
    return String(q.selected_answer).split(",").map(s => s.trim()).filter(Boolean);
  }

  function updateHeaderProgress() {
    const done = questions.filter(q => q.is_submitted || (q.selected_answer && q.selected_answer.trim() !== "")).length;
    progressText.textContent = `Question ${currentIdx + 1} of ${questions.length} · ${done} answered`;
    const pct = questions.length ? Math.round((done / questions.length) * 100) : 0;
    progressBar.style.width = `${pct}%`;
  }

  function renderPalette() {
    paletteEl.innerHTML = "";
    questions.forEach((q, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = idx + 1;
      btn.className = "btn btn-sm mono";
      btn.style.width = "38px";
      btn.style.height = "36px";
      btn.style.padding = "0";
      btn.style.borderRadius = "8px";

      if (mode === "practice" && q.is_submitted && q.is_correct === true) {
        btn.style.background = "var(--success-soft)";
        btn.style.borderColor = "rgba(34,197,94,0.5)";
        btn.style.color = "#86efac";
      } else if (mode === "practice" && q.is_submitted && q.is_correct === false) {
        btn.style.background = "var(--danger-soft)";
        btn.style.borderColor = "rgba(239,68,68,0.5)";
        btn.style.color = "#fca5a5";
      } else if (q.selected_answer && q.selected_answer.trim() !== "") {
        btn.style.background = "var(--accent-primary-soft)";
        btn.style.borderColor = "rgba(124,92,255,0.5)";
        btn.style.color = "#ddd6fe";
      } else {
        btn.style.background = "rgba(148,163,184,0.08)";
        btn.style.borderColor = "var(--border-strong)";
        btn.style.color = "var(--text-secondary)";
      }

      if (idx === currentIdx) {
        btn.style.outline = "2px solid var(--accent-blue)";
        btn.style.outlineOffset = "2px";
      }

      btn.addEventListener("click", () => {
        currentIdx = idx;
        renderQuestion();
      });
      paletteEl.appendChild(btn);
    });
  }

  function renderQuestion() {
    const q = questions[currentIdx];
    if (!q) return;

    const locked = mode === "practice" && q.is_submitted;
    const selectedList = getSelectedArray(q);
    const esc = JeeAce.escapeHtml;

    let answerHtml = "";
    if (q.question_type === "single_mcq" || q.question_type === "multi_mcq") {
      const hint = q.question_type === "multi_mcq"
        ? '<p class="form-hint" style="margin:-8px 0 12px;">Select all options that apply.</p>'
        : "";
      answerHtml = hint + '<div class="options-list">' + q.options.map(opt => {
        const isSel = selectedList.includes(opt.label);
        let cls = "option-item";
        if (locked) {
          cls += " locked";
          if (opt.is_correct) cls += " correct";
          else if (isSel && !opt.is_correct) cls += " incorrect";
        } else if (isSel) {
          cls += " selected";
        }
        return `
          <button type="button" class="${cls}" data-opt="${esc(opt.label)}" ${locked ? "disabled" : ""}>
            <span class="option-key">${esc(opt.label)}</span>
            <span class="option-text">${esc(opt.text)}</span>
          </button>
        `;
      }).join("") + "</div>";
    } else {
      answerHtml = `
        <div class="form-group" style="max-width:300px;">
          <label class="form-label" for="numInput">Enter Numerical Value</label>
          <input id="numInput" type="text" inputmode="decimal" class="form-control mono" style="font-size:17px;"
                 placeholder="e.g. 42 or 0.25" value="${esc(q.selected_answer || "")}" ${locked ? "disabled" : ""} />
        </div>
      `;
    }

    let explanationHtml = "";
    if (locked && q.explanation !== undefined) {
      const isOk = q.is_correct === true;
      explanationHtml = `
        <div class="explanation-box ${isOk ? "is-correct" : "is-incorrect"}">
          <div class="explanation-title">
            <i data-lucide="${isOk ? "check-circle-2" : "x-circle"}" style="width:17px;height:17px;"></i>
            <span>${isOk ? `Correct! (+${q.marks_awarded} marks)` : `Incorrect (${q.marks_awarded} marks) · Correct Answer: ${esc(q.correct_answer)}`}</span>
          </div>
          <div class="explanation-body">${esc(q.explanation)}</div>
        </div>
      `;
    }

    const imgHtml = q.image_filename
      ? `<div class="question-image-box"><img src="/static/uploads/${esc(q.image_filename)}" alt="Question diagram" /></div>`
      : "";

    stage.innerHTML = `
      <div class="question-meta">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="mono" style="font-weight:700;color:var(--text-secondary);">Q${currentIdx + 1}</span>
          <span class="badge badge-neutral"><span class="subject-pill-dot" style="background:${esc(q.subject_color)};"></span>${esc(q.subject_name)} · ${esc(q.chapter_name)}</span>
          <span class="badge ${diffBadge(q.difficulty)}">${esc(q.difficulty)}</span>
          <span class="badge badge-purple">${typeLabel(q.question_type)}</span>
          ${q.is_sample ? '<span class="badge badge-sample">Sample</span>' : ""}
        </div>
        <div style="display:flex;align-items:center;gap:10px;">
          <span class="mono" style="font-size:12px;color:var(--text-muted);">+${q.marks} / −${q.negative_marks}</span>
          <button type="button" class="btn btn-secondary btn-sm bookmark-btn ${q.is_bookmarked ? "active" : ""}" id="bmToggleBtn">
            <i data-lucide="bookmark"></i><span>${q.is_bookmarked ? "Bookmarked" : "Bookmark"}</span>
          </button>
        </div>
      </div>

      <p class="question-statement">${esc(q.statement)}</p>
      ${imgHtml}
      ${answerHtml}
      ${explanationHtml}

      <div class="practice-actions">
        <div style="display:flex;gap:8px;">
          <button type="button" class="btn btn-secondary" id="prevBtn" ${currentIdx === 0 ? "disabled" : ""}>
            <i data-lucide="chevron-left"></i><span>Previous</span>
          </button>
          ${!locked
            ? `<button type="button" class="btn btn-primary" id="submitAnswerBtn">
                 <i data-lucide="${mode === "practice" ? "check" : "save"}"></i>
                 <span>${mode === "practice" ? "Submit Answer" : "Save Answer"}</span>
               </button>`
            : ""}
        </div>
        <div>
          ${currentIdx < questions.length - 1
            ? `<button type="button" class="btn btn-blue" id="nextBtn">
                 <span>Next Question</span><i data-lucide="chevron-right"></i>
               </button>`
            : `<button type="button" class="btn btn-success" id="finishInlineBtn">
                 <i data-lucide="check-check"></i><span>Finish Session</span>
               </button>`}
        </div>
      </div>
    `;

    // Bind option selection
    if (!locked) {
      stage.querySelectorAll(".option-item").forEach(btn => {
        btn.addEventListener("click", () => {
          const lbl = btn.dataset.opt;
          if (q.question_type === "single_mcq") {
            q.selected_answer = lbl;
          } else {
            const set = new Set(getSelectedArray(q));
            if (set.has(lbl)) set.delete(lbl);
            else set.add(lbl);
            q.selected_answer = Array.from(set).sort().join(",");
          }
          renderQuestion();
        });
      });

      const numInput = document.getElementById("numInput");
      if (numInput) {
        numInput.addEventListener("input", () => {
          q.selected_answer = numInput.value.trim();
        });
      }
    }

    document.getElementById("bmToggleBtn")?.addEventListener("click", async () => {
      const res = await JeeAce.api(`/api/bookmarks/${q.id}`, { method: "POST" });
      if (res.ok) {
        q.is_bookmarked = res.bookmarked;
        JeeAce.toast(res.bookmarked ? "Added to Bookmarks." : "Removed from Bookmarks.", "info");
        renderQuestion();
      } else {
        JeeAce.toast(res.error || "Failed to update bookmark.", "error");
      }
    });

    document.getElementById("prevBtn")?.addEventListener("click", () => {
      if (currentIdx > 0) {
        currentIdx--;
        renderQuestion();
      }
    });

    document.getElementById("nextBtn")?.addEventListener("click", () => {
      if (currentIdx < questions.length - 1) {
        currentIdx++;
        renderQuestion();
      }
    });

    document.getElementById("submitAnswerBtn")?.addEventListener("click", () => submitAnswer(q));
    document.getElementById("finishInlineBtn")?.addEventListener("click", finishSession);

    updateHeaderProgress();
    renderPalette();
    if (window.lucide) lucide.createIcons();
  }

  async function submitAnswer(q) {
    const val = (q.selected_answer || "").trim();
    if (mode === "practice" && !val) {
      JeeAce.toast("Select or enter an answer first.", "error");
      return;
    }

    const res = await JeeAce.api(`/api/practice/${attemptId}/answer`, {
      method: "POST",
      body: { question_id: q.id, answer: val },
    });
    if (!res.ok) {
      JeeAce.toast(res.error || "Could not submit answer.", "error");
      return;
    }

    q.selected_answer = res.selected_answer;
    if (mode === "practice") {
      q.is_submitted = true;
      q.is_correct = res.is_correct;
      q.marks_awarded = res.marks_awarded;
      q.correct_answer = res.correct_answer;
      q.explanation = res.explanation;
      q.options = res.options;
      JeeAce.toast(
        res.is_correct ? "Correct answer!" : "Saved to your Mistake Notebook for review.",
        res.is_correct ? "success" : "info"
      );
    } else {
      q.is_submitted = Boolean(res.selected_answer);
      JeeAce.toast("Answer saved (hidden until finish).", "success");
    }
    renderQuestion();
  }

  async function finishSession() {
    finishBtn.disabled = true;
    const res = await JeeAce.api(`/api/practice/${attemptId}/finish`, { method: "POST" });
    if (res.ok && res.redirect_url) {
      window.location.href = res.redirect_url;
    } else {
      finishBtn.disabled = false;
      JeeAce.toast(res.error || "Could not finish session.", "error");
    }
  }

  finishBtn?.addEventListener("click", finishSession);

  async function load() {
    const res = await JeeAce.api(`/api/practice/${attemptId}/state`);
    if (!res.ok) {
      stage.innerHTML = `<div class="empty-state"><h3>Unable to load session</h3><p>${JeeAce.escapeHtml(res.error || "")}</p></div>`;
      return;
    }
    questions = res.questions || [];
    if (!questions.length) {
      stage.innerHTML = `<div class="empty-state"><h3>No questions available</h3></div>`;
      return;
    }
    renderQuestion();
  }

  load();
})();
