window.JeeAce = (() => {
  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  async function api(url, options = {}) {
    const headers = Object.assign(
      { "X-CSRF-Token": getCsrfToken() },
      options.headers || {}
    );
    let body = options.body;
    if (body !== undefined && !(body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(body);
    }
    try {
      const resp = await fetch(url, {
        method: options.method || "GET",
        headers,
        body,
        credentials: "same-origin",
      });
      const json = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
      json._status = resp.status;
      return json;
    } catch (err) {
      return { ok: false, error: "Network error. Please check if the server is running." };
    }
  }

  function toast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(8px)";
      el.style.transition = "all 180ms ease";
      setTimeout(() => el.remove(), 200);
    }, 3200);
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function initSidebar() {
    const menuBtn = document.getElementById("mobileMenuBtn");
    const sidebar = document.getElementById("sidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    if (!menuBtn || !sidebar || !backdrop) return;

    const close = () => {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
    };
    menuBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });
    backdrop.addEventListener("click", close);
  }

  function initConfirmForms() {
    const modal = document.getElementById("confirmModal");
    if (!modal) return;
    const titleEl = document.getElementById("confirmModalTitle");
    const msgEl = document.getElementById("confirmModalMessage");
    const cancelBtn = document.getElementById("confirmModalCancel");
    const okBtn = document.getElementById("confirmModalOk");

    let pendingForm = null;

    const closeModal = () => {
      modal.classList.remove("open");
      pendingForm = null;
    };

    cancelBtn?.addEventListener("click", closeModal);
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeModal();
    });

    okBtn?.addEventListener("click", () => {
      if (pendingForm) {
        const f = pendingForm;
        pendingForm = null;
        modal.classList.remove("open");
        f.dataset.confirmed = "1";
        f.submit();
      }
    });

    document.addEventListener("submit", (e) => {
      const form = e.target;
      if (!(form instanceof HTMLFormElement)) return;
      if (!form.dataset.confirmTitle || form.dataset.confirmed === "1") return;
      e.preventDefault();
      pendingForm = form;
      titleEl.textContent = form.dataset.confirmTitle;
      msgEl.textContent = form.dataset.confirmMessage || "Are you sure you want to continue?";
      modal.classList.add("open");
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (window.lucide) lucide.createIcons();
    initSidebar();
    initConfirmForms();
  });

  return { api, toast, escapeHtml, getCsrfToken };
})();
