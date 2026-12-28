(() => {
  const sSel = document.getElementById("qSubject");
  const cSel = document.getElementById("qChapter");
  const typeSel = document.getElementById("qType");
  const mcqPanel = document.getElementById("mcqOptionsPanel");
  const numPanel = document.getElementById("numericalPanel");
  const mcqHint = document.getElementById("mcqHint");
  const negInput = document.getElementById("qNeg");

  if (!sSel || !cSel || !typeSel) return;

  function populateChapters() {
    const sId = Number(sSel.value);
    cSel.innerHTML = '<option value="">Choose Chapter…</option>';
    const subj = (typeof SUBJECTS_CATALOG !== "undefined" ? SUBJECTS_CATALOG : []).find(s => s.id === sId);
    if (!subj) return;
    subj.chapters.forEach(ch => {
      const opt = document.createElement("option");
      opt.value = ch.id;
      opt.textContent = ch.is_active ? ch.name : `${ch.name} (hidden)`;
      if (typeof initialChapterId !== "undefined" && String(ch.id) === String(initialChapterId)) {
        opt.selected = true;
      }
      cSel.appendChild(opt);
    });
  }

  function syncTypeUI() {
    const t = typeSel.value;
    const isNum = t === "numerical";
    mcqPanel.style.display = isNum ? "none" : "flex";
    numPanel.style.display = isNum ? "grid" : "none";

    document.querySelectorAll(".single-correct-ctrl").forEach(el => {
      el.style.display = t === "single_mcq" ? "flex" : "none";
    });
    document.querySelectorAll(".multi-correct-ctrl").forEach(el => {
      el.style.display = t === "multi_mcq" ? "flex" : "none";
    });
    if (mcqHint) {
      mcqHint.textContent = t === "multi_mcq"
        ? "Check all correct options"
        : "Select exactly one correct option";
    }
    if (isNum && negInput && negInput.value === "1") {
      negInput.value = "0";
    }
  }

  sSel.addEventListener("change", populateChapters);
  typeSel.addEventListener("change", syncTypeUI);

  populateChapters();
  syncTypeUI();
})();
