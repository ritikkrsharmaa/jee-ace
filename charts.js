// Chart.js styling helpers for JEE Ace dark navy theme
const CHART_TEXT = "#94a3b8";
const CHART_GRID = "rgba(148, 163, 184, 0.1)";

function baseChartOptions(overrides = {}) {
  return Object.assign(
    {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          labels: { color: CHART_TEXT, font: { family: "Inter, sans-serif", size: 12 }, boxWidth: 12, usePointStyle: true },
        },
        tooltip: {
          backgroundColor: "#0e1526",
          borderColor: "rgba(148, 163, 184, 0.25)",
          borderWidth: 1,
          titleColor: "#f1f5f9",
          bodyColor: "#cbd5e1",
          padding: 10,
          cornerRadius: 8,
        },
      },
      scales: {
        x: {
          ticks: { color: CHART_TEXT, font: { size: 11.5 } },
          grid: { color: "transparent" },
        },
        y: {
          beginAtZero: true,
          ticks: { color: CHART_TEXT, font: { size: 11.5 } },
          grid: { color: CHART_GRID },
        },
      },
    },
    overrides
  );
}

function renderWeeklyActivityChart(canvasId, data) {
  const el = document.getElementById(canvasId);
  if (!el || typeof Chart === "undefined") return;
  new Chart(el, {
    type: "bar",
    data: {
      labels: data.map(d => d.label),
      datasets: [
        {
          label: "Attempted",
          data: data.map(d => d.attempted),
          backgroundColor: "rgba(124, 92, 255, 0.78)",
          borderRadius: 6,
          maxBarThickness: 28,
        },
        {
          label: "Correct",
          data: data.map(d => d.correct),
          backgroundColor: "rgba(34, 197, 94, 0.78)",
          borderRadius: 6,
          maxBarThickness: 28,
        },
      ],
    },
    options: baseChartOptions({
      scales: {
        x: { ticks: { color: CHART_TEXT }, grid: { display: false } },
        y: { beginAtZero: true, ticks: { color: CHART_TEXT, precision: 0 }, grid: { color: CHART_GRID } },
      },
    }),
  });
}

function renderSubjectAccuracyChart(canvasId, stats) {
  const el = document.getElementById(canvasId);
  if (!el || typeof Chart === "undefined") return;
  new Chart(el, {
    type: "bar",
    data: {
      labels: stats.map(s => s.subject || s.name),
      datasets: [
        {
          label: "Accuracy (%)",
          data: stats.map(s => s.accuracy),
          backgroundColor: stats.map(s => s.color || "#7c5cff"),
          borderRadius: 8,
          maxBarThickness: 46,
        },
      ],
    },
    options: baseChartOptions({
      scales: {
        x: { ticks: { color: CHART_TEXT }, grid: { display: false } },
        y: { beginAtZero: true, max: 100, ticks: { color: CHART_TEXT, callback: v => `${v}%` }, grid: { color: CHART_GRID } },
      },
    }),
  });
}

function renderDifficultyChart(canvasId, stats) {
  const el = document.getElementById(canvasId);
  if (!el || typeof Chart === "undefined") return;
  new Chart(el, {
    type: "bar",
    data: {
      labels: stats.map(s => s.difficulty),
      datasets: [
        {
          label: "Accuracy (%)",
          data: stats.map(s => s.accuracy),
          backgroundColor: ["#22c55e", "#f59e0b", "#ef4444"],
          borderRadius: 8,
          maxBarThickness: 48,
        },
      ],
    },
    options: baseChartOptions({
      scales: {
        x: { ticks: { color: CHART_TEXT }, grid: { display: false } },
        y: { beginAtZero: true, max: 100, ticks: { color: CHART_TEXT, callback: v => `${v}%` }, grid: { color: CHART_GRID } },
      },
    }),
  });
}

function renderScoreHistoryChart(canvasId, history) {
  const el = document.getElementById(canvasId);
  if (!el || typeof Chart === "undefined") return;
  new Chart(el, {
    type: "line",
    data: {
      labels: history.map((h, i) => `T${i + 1}: ${h.title.slice(0, 14)}`),
      datasets: [
        {
          label: "Score (%)",
          data: history.map(h => h.score_pct),
          borderColor: "#3b82f6",
          backgroundColor: "rgba(59, 130, 246, 0.16)",
          fill: true,
          tension: 0.35,
          pointRadius: 4,
          pointBackgroundColor: "#60a5fa",
        },
        {
          label: "Accuracy (%)",
          data: history.map(h => h.accuracy),
          borderColor: "#a78bfa",
          backgroundColor: "transparent",
          borderDash: [4, 4],
          tension: 0.35,
          pointRadius: 3,
        },
      ],
    },
    options: baseChartOptions({
      scales: {
        x: { ticks: { color: CHART_TEXT, maxRotation: 20 }, grid: { display: false } },
        y: { beginAtZero: true, max: 100, ticks: { color: CHART_TEXT, callback: v => `${v}%` }, grid: { color: CHART_GRID } },
      },
    }),
  });
}

function renderResultOutcomeChart(canvasId, outcome) {
  const el = document.getElementById(canvasId);
  if (!el || typeof Chart === "undefined") return;
  new Chart(el, {
    type: "doughnut",
    data: {
      labels: ["Correct", "Incorrect", "Unattempted"],
      datasets: [
        {
          data: [outcome.correct, outcome.incorrect, outcome.unattempted],
          backgroundColor: ["#22c55e", "#ef4444", "#475569"],
          borderColor: "#131c31",
          borderWidth: 3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "66%",
      plugins: {
        legend: {
          position: "bottom",
          labels: { color: CHART_TEXT, padding: 14, font: { size: 12 }, usePointStyle: true },
        },
      },
    },
  });
}
