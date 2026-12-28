(() => {
  const root = document.getElementById("cbtApp");
  if (!root) return;

  const attemptId = Number(root.dataset.attemptId);
  const stage = document.getElementById("cbtQuestionStage");
  const paletteEl = document.getElementById("cbtPalette");
  const timerBox = document.getElementById("cbtTimer");
  const timerText = document.getElementById("timerText");
  const saveStatus = document.getElementById("saveStatus");
  const sidebar = document.getElementById("cbtSidebar");

  const modal = document.getElementById("submitConfirmModal");
  const openSubmitBtn = document.getElementById("openSubmitModalBtn");
  const sidebarSubmitBtn = document.getElementById("sidebarSubmitBtn");
  const cancelSubmitBtn = document.getElementById("cancelSubmitBtn");
  const confirmSubmitBtn = document.getElementById("confirmSubmitBtn");

  let questions = [];
  let visited = new Set([0]);
  let currentIdx = 0;
  let remainingSeconds = 0;
  let timerHandle = null;
  let isSubmitting = false;

  function formatClock(sec) {
    const s = Math.max(0, Math.floor(sec));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    const pad = n => String(n).padStart(2, "0");
    return h > 0 ? `${pad(h)}:${pad(m)}:${pad(r)}` : `${pad(m)}:${pad(r)}`;
  }

  function startTimer() {
    if (timerHandle) clearInterval(timerHandle);
    const tick = () => {
      timerText.textContent = formatClock(remainingSeconds);
      timerBox.classList.toggle("warning", remainingSeconds <= 300 && remainingSeconds > 60);
      timerBox.classList.toggle("danger", remainingSeconds <= 60);

      if (remainingSeconds <= 0) {
        clearInterval(timerHandle);
        JeeAce.toast("Time is up! Submitting your mock test automatically…", "info");
        submitTest(true);
        return;
      }
      remainingSeconds -= 1;
    };
    tick();
    timerHandle = setInterval(tick, 1000);
  }

  function isAnswered(q) {
    return q.selected_answer !== undefined && q.selected_answer !== null && String(q.selected_answer).trim() !== "";
  }

  function updateCountsAndPalette() {
    let answered = 0;
    let notAnswered = 0;
    let marked = 0;
    let notVisited = 0;

    paletteEl.innerHTML = "";
    questions.forEach((q, idx) => {
      const hasAns = isAnswered(q);
      const isMark = Boolean(q.is_marked_for_review);
      const isVis = visited.has(idx) || hasAns || isMark;

      let stateClass = "";
      if (hasAns && isMark) {
        stateClass = "answered-marked";
        answered++;
        marked++;
      } else if (isMark) {
        stateClass = "marked";
        marked++;
      } else if (hasAns) {
        stateClass = "answered";
        answered++;
      } else if (isVis) {
        stateClass = "not-answered";
        notAnswered++;
      } else {
        notVisited++;
      }

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `palette-btn ${stateClass} ${idx === currentIdx ? "current" : ""}`;
      btn.textContent = idx + 1;
      btn.addEventListener("click", () => goToQuestion(idx));
      paletteEl.appendChild(btn);
    });

    document.getElementById("cntAnswered").textContent = `${answered} Answered`;
    document.getElementById("cntNotAnswered").textContent = `${notAnswered} Not Answered`;
    document.getElementById("cntMarked").textContent = `${marked} Review`;
    document.getElementById("cntNotVisited").textContent = `${notVisited} Not Visited`;
  }

  function renderQuestion() {
    const q = questions[currentIdx];
    if (!q) return;
    visited.add(currentIdx);

    const esc = JeeAce.escapeHtml;
    const selList = isAnswered(q) ? String(q.selected_answer).split(",").map(s => s.trim()) : [];

    const typeName = q.question_type === "single_mcq"
      ? "Single Correct MCQ"
      : q.question_type === "multi_mcq"
      ? "Multiple Correct MCQ"
      : "Numerical Answer";

    let bodyHtml = "";
    if (q.question_type === "single_mcq" || q.question_type === "multi_mcq") {
      bodyHtml = (q.question_type === "multi_mcq"
        ? '<p class="form-hint" style="margin:-8px 0 12px;">Select one or more options.</p>'
        : "") +
        '<div class="options-list">' +
        q.options.map(opt => `
          <button type="button" class="option-item ${selList.includes(opt.label) ? "selected" : ""}" data-opt="${esc(opt.label)}">
            <span class="option-key">${esc(opt.label)}</span>
            <span class="option-text">${esc(opt.text)}</span>
          </button>
        `).join("") +
        "</div>";
    } else {
      bodyHtml = `
        <div class="form-group" style="max-width:300px;">
          <label class="form-label" for="cbtNumInput">Your Numerical Answer</label>
          <input id="cbtNumInput" type="text" inputmode="decimal" class="form-control mono" style="font-size:18px;"
                 placeholder="Enter value…" value="${esc(q.selected_answer || "")}" />
        </div>
      `;
    }

    const imgHtml = q.image_filename
      ? `<div class="question-image-box"><img src="/static/uploads/${esc(q.image_filename)}" alt="Question diagram" /></div>`
      : "";

    stage.innerHTML = `
      <div class="question-meta">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="mono" style="font-weight:700;font-size:14px;">Question ${currentIdx + 1} of ${questions.length}</span>
          <span class="badge badge-neutral"><span class="subject-pill-dot" style="background:${esc(q.subject_color)};"></span>${esc(q.subject_name)}</span>
          <span class="badge badge-neutral">${esc(q.chapter_name)}</span>
          <span class="badge badge-purple">${typeName}</span>
          ${q.is_sample ? '<span class="badge badge-sample">Sample</span>' : ""}
        </div>
        <div style="display:flex;align-items:center;gap:10px;">
          <span class="mono" style="font-size:12px;color:var(--text-muted);">+${q.marks} / −${q.negative_marks}</span>
          <button type="button" class="btn btn-secondary btn-sm bookmark-btn ${q.is_bookmarked ? "active" : ""}" id="cbtBmBtn">
            <i data-lucide="bookmark"></i><span>${q.is_bookmarked ? "Saved" : "Bookmark"}</span>
          </button>
        </div>
      </div>
      <p class="question-statement">${esc(q.statement)}</p>
      ${imgHtml}
      ${bodyHtml}
    `;

    stage.querySelectorAll(".option-item").forEach(btn => {
      btn.addEventListener("click", () => {
        const lbl = btn.dataset.opt;
        if (q.question_type === "single_mcq") {
          q.selected_answer = lbl;
        } else {
          const set = new Set(isAnswered(q) ? String(q.selected_answer).split(",").map(s => s.trim()).filter(Boolean) : []);
          if (set.has(lbl)) set.delete(lbl);
          else set.add(lbl);
          q.selected_answer = Array.from(set).sort().join(",");
        }
        renderQuestion();
        persistCurrent(q);
      });
    });

    const numInput = document.getElementById("cbtNumInput");
    if (numInput) {
      numInput.addEventListener("input", () => {
        q.selected_answer = numInput.value.trim();
        updateCountsAndPalette();
      });
      numInput.addEventListener("change", () => persistCurrent(q));
    }

    document.getElementById("cbtBmBtn")?.addEventListener("click", async () => {
      const res = await JeeAce.api(`/api/bookmarks/${q.id}`, { method: "POST" });
      if (res.ok) {
        q.is_bookmarked = res.bookmarked;
        JeeAce.toast(res.bookmarked ? "Bookmarked." : "Bookmark removed.", "info");
        renderQuestion();
      }
    });

    document.getElementById("prevQBtn").disabled = currentIdx === 0;
    updateCountsAndPalette();
    if (window.lucide) lucide.createIcons();
  }

  async function persistCurrent(q) {
    saveStatus.textContent = "Saving…";
    const res = await JeeAce.api(`/api/tests/attempt/${attemptId}/save`, {
      method: "POST",
      body: {
        question_id: q.id,
        answer: q.selected_answer || "",
        is_marked_for_review: Boolean(q.is_marked_for_review),
      },
    });
    if (res.expired && res.redirect_url) {
      window.location.href = res.redirect_url;
      return;
    }
    saveStatus.textContent = res.ok ? "All changes saved" : "Save retry pending";
  }

  async function goToQuestion(idx) {
    const prevQ = questions[currentIdx];
    if (prevQ) await persistCurrent(prevQ);
    currentIdx = Math.max(0, Math.min(questions.length - 1, idx));
    sidebar?.classList.remove("open");
    renderQuestion();
  }

  document.getElementById("prevQBtn")?.addEventListener("click", () => goToQuestion(currentIdx - 1));

  document.getElementById("saveNextBtn")?.addEventListener("click", async () => {
    const q = questions[currentIdx];
    if (q) await persistCurrent(q);
    if (currentIdx < questions.length - 1) {
      currentIdx += 1;
      renderQuestion();
    } else {
      JeeAce.toast("Last question saved. Click Submit Test when ready.", "success");
    }
  });

  document.getElementById("markReviewBtn")?.addEventListener("click", async () => {
    const q = questions[currentIdx];
    if (!q) return;
    q.is_marked_for_review = !q.is_marked_for_review;
    await persistCurrent(q);
    if (currentIdx < questions.length - 1) {
      currentIdx += 1;
    }
    renderQuestion();
  });

  document.getElementById("clearRespBtn")?.addEventListener("click", async () => {
    const q = questions[currentIdx];
    if (!q) return;
    q.selected_answer = "";
    await persistCurrent(q);
    renderQuestion();
  });

  document.getElementById("paletteToggleBtn")?.addEventListener("click", () => {
    sidebar?.classList.toggle("open");
  });

  function openSubmitModal() {
    const ans = questions.filter(isAnswered).length;
    const marked = questions.filter(q => q.is_marked_for_review).length;
    document.getElementById("sumAnswered").textContent = ans;
    document.getElementById("sumUnanswered").textContent = questions.length - ans;
    document.getElementById("sumMarked").textContent = marked;
    modal.classList.add("open");
  }

  openSubmitBtn?.addEventListener("click", openSubmitModal);
  sidebarSubmitBtn?.addEventListener("click", openSubmitModal);
  cancelSubmitBtn?.addEventListener("click", () => modal.classList.remove("open"));
  confirmSubmitBtn?.addEventListener("click", () => submitTest(false));

  async function submitTest(auto = false) {
    if (isSubmitting) return;
    isSubmitting = true;
    confirmSubmitBtn.disabled = true;

    const currentQ = questions[currentIdx];
    if (currentQ && !auto) {
      await persistCurrent(currentQ);
    }

    const res = await JeeAce.api(`/api/tests/attempt/${attemptId}/submit`, {
      method: "POST",
      body: { auto_submitted: auto },
    });
    if (res.ok && res.redirect_url) {
      if (timerHandle) clearInterval(timerHandle);
      window.location.href = res.redirect_url;
    } else {
      isSubmitting = false;
      confirmSubmitBtn.disabled = false;
      JeeAce.toast(res.error || "Could not submit test. Please try again.", "error");
    }
  }

  async function init() {
    const res = await JeeAce.api(`/api/tests/attempt/${attemptId}/state`);
    if (!res.ok) {
      stage.innerHTML = `<div class="empty-state"><h3>Unable to load test</h3><p>${JeeAce.escapeHtml(res.error || "")}</p></div>`;
      return;
    }
    if (res.redirect_url) {
      window.location.href = res.redirect_url;
      return;
    }
    questions = res.questions || [];
    remainingSeconds = Number(res.attempt.remaining_seconds || 0);
    if (!questions.length) {
      stage.innerHTML = `<div class="empty-state"><h3>This mock test has no questions.</h3></div>`;
      return;
    }
    renderQuestion();
    startTimer();
  }

  init();
})();
