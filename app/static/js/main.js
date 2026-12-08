/* BorrowBack Global UI Utilities: CSRF Fetch, Toasts, Modals, Theme Toggle */

(function () {
  "use strict";

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message, type) {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = "toast toast-" + (type || "info");
    toast.innerHTML =
      "<span>" +
      escapeHtml(message) +
      '</span><button type="button" class="btn btn-ghost btn-sm" aria-label="Close">&times;</button>';
    toast.querySelector("button").addEventListener("click", () => toast.remove());
    container.appendChild(toast);
    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, 4500);
  }

  async function apiFetch(url, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    const method = (opts.method || "GET").toUpperCase();
    const headers = Object.assign({}, opts.headers);

    if (method !== "GET" && method !== "HEAD") {
      headers["X-CSRFToken"] = getCsrfToken();
      if (opts.body && typeof opts.body === "object" && !(opts.body instanceof FormData)) {
        headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(opts.body);
      }
    }
    opts.headers = headers;
    opts.credentials = "same-origin";

    const response = await fetch(url, opts);
    let data = null;
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await response.json();
    }

    if (!response.ok) {
      if (response.status === 401) {
        window.location.href = "/login";
        throw new Error("Please sign in to continue.");
      }
      const message =
        (data && data.error) || "Request failed with status " + response.status;
      const err = new Error(message);
      err.status = response.status;
      err.data = data;
      throw err;
    }

    return data;
  }

  function openModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.add("open");
  }

  function closeModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.remove("open");
  }

  function confirmDialog(opts) {
    return new Promise((resolve) => {
      const modal = document.getElementById("confirm-modal");
      if (!modal) {
        resolve(false);
        return;
      }
      document.getElementById("confirm-modal-title").textContent =
        opts.title || "Confirm Action";
      document.getElementById("confirm-modal-message").textContent =
        opts.message || "Are you sure you want to continue?";

      const okBtn = document.getElementById("confirm-modal-ok");
      const cancelBtn = document.getElementById("confirm-modal-cancel");
      okBtn.textContent = opts.confirmText || "Confirm";
      okBtn.className = "btn " + (opts.danger ? "btn-danger" : "btn-primary");

      function cleanup(result) {
        modal.classList.remove("open");
        okBtn.removeEventListener("click", onOk);
        cancelBtn.removeEventListener("click", onCancel);
        resolve(result);
      }
      function onOk() {
        cleanup(true);
      }
      function onCancel() {
        cleanup(false);
      }
      okBtn.addEventListener("click", onOk);
      cancelBtn.addEventListener("click", onCancel);
      modal.classList.add("open");
    });
  }

  function setButtonLoading(btn, isLoading, loadingText) {
    if (!btn) return;
    if (isLoading) {
      btn.dataset.originalHtml = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML =
        '<span class="spinner"></span> ' + escapeHtml(loadingText || "Saving...");
    } else {
      btn.disabled = false;
      if (btn.dataset.originalHtml) {
        btn.innerHTML = btn.dataset.originalHtml;
      }
    }
  }

  function applyTheme(theme) {
    const t = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", t);
    try {
      localStorage.setItem("bb_theme", t);
    } catch (_) {}
    const icon = document.getElementById("theme-toggle-icon");
    if (icon) {
      icon.className = t === "dark" ? "bi bi-sun" : "bi bi-moon-stars";
    }
  }

  function statusBadge(status) {
    const map = {
      "Fully Paid": "badge-success",
      Confirmed: "badge-success",
      Sent: "badge-success",
      "Partially Paid": "badge-primary",
      Scheduled: "badge-primary",
      Pending: "badge-warning",
      Due: "badge-warning",
      Overdue: "badge-danger",
      Disputed: "badge-danger",
      Expired: "badge-neutral",
      Dismissed: "badge-neutral",
      "Not Requested": "badge-neutral",
    };
    const cls = map[status] || "badge-neutral";
    return '<span class="badge ' + cls + '">' + escapeHtml(status) + "</span>";
  }

  document.addEventListener("DOMContentLoaded", function () {
    // Initialize theme
    let savedTheme = document.documentElement.getAttribute("data-theme") || "light";
    try {
      const stored = localStorage.getItem("bb_theme");
      if (stored === "dark" || stored === "light") savedTheme = stored;
    } catch (_) {}
    applyTheme(savedTheme);

    const themeBtn = document.getElementById("theme-toggle-btn");
    if (themeBtn) {
      themeBtn.addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme");
        applyTheme(current === "dark" ? "light" : "dark");
      });
    }

    // Mobile sidebar drawer
    const menuBtn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("app-sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    function toggleSidebar(open) {
      if (!sidebar || !backdrop) return;
      sidebar.classList.toggle("open", open);
      backdrop.classList.toggle("open", open);
    }
    if (menuBtn) menuBtn.addEventListener("click", () => toggleSidebar(true));
    if (backdrop) backdrop.addEventListener("click", () => toggleSidebar(false));

    // Modal close buttons and backdrop click
    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => {
        closeModal(btn.getAttribute("data-close-modal"));
      });
    });
    document.querySelectorAll(".modal-backdrop").forEach((bd) => {
      bd.addEventListener("click", (e) => {
        if (e.target === bd && bd.id !== "confirm-modal") {
          bd.classList.remove("open");
        }
      });
    });
  });

  window.BorrowBack = {
    apiFetch,
    showToast,
    openModal,
    closeModal,
    confirmDialog,
    setButtonLoading,
    escapeHtml,
    statusBadge,
    applyTheme,
  };
})();
