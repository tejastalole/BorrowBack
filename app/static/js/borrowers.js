/* Borrowers directory CRUD, search, and filtering */

(function () {
  "use strict";

  let borrowersCache = [];

  async function loadBorrowers() {
    const container = document.getElementById("borrowers-table-container");
    if (!container) return;

    const search = encodeURIComponent(
      document.getElementById("borrower-search").value.trim()
    );
    const filter = encodeURIComponent(
      document.getElementById("borrower-filter").value
    );

    try {
      const res = await BorrowBack.apiFetch(
        `/api/borrowers?search=${search}&filter=${filter}`
      );
      borrowersCache = res.borrowers || [];
      renderBorrowers(borrowersCache);
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${BorrowBack.escapeHtml(
        err.message
      )}</div>`;
    }
  }

  function renderBorrowers(items) {
    const container = document.getElementById("borrowers-table-container");
    if (!items.length) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="empty-state-icon"><i class="bi bi-people"></i></div>
          <h3>No borrowers found</h3>
          <p>Add a friend, family member, roommate, or colleague to start tracking money lent.</p>
          <button type="button" class="btn btn-primary" id="empty-add-borrower-btn">Add Borrower</button>
        </div>`;
      const btn = document.getElementById("empty-add-borrower-btn");
      if (btn) btn.addEventListener("click", () => openCreateModal());
      return;
    }

    const rows = items
      .map((b) => {
        const s = b.summary || {};
        return `
          <tr>
            <td>
              <a href="/borrowers/${b.id}" class="fw-600">${BorrowBack.escapeHtml(
          b.full_name
        )}</a>
              <div class="text-muted" style="font-size: 12px;">${BorrowBack.escapeHtml(
                b.notes || ""
              )}</div>
            </td>
            <td>
              <div>${BorrowBack.escapeHtml(b.phone || "-")}</div>
              <div class="text-muted" style="font-size: 12px;">${BorrowBack.escapeHtml(
                b.email || ""
              )}</div>
            </td>
            <td>${s.total_loans || 0} (${s.active_loans || 0} active)</td>
            <td>${BorrowBack.escapeHtml(s.total_lent_formatted || "₹0")}</td>
            <td class="fw-600">${BorrowBack.escapeHtml(
              s.outstanding_formatted || "₹0"
            )}</td>
            <td class="text-right">
              <div class="flex gap-2" style="justify-content: flex-end;">
                <a href="/borrowers/${b.id}" class="btn btn-ghost btn-sm" title="View History"><i class="bi bi-eye"></i></a>
                <button type="button" class="btn btn-ghost btn-sm edit-b-btn" data-id="${
                  b.id
                }" title="Edit"><i class="bi bi-pencil"></i></button>
                <button type="button" class="btn btn-ghost btn-sm delete-b-btn text-danger" data-id="${
                  b.id
                }" title="Delete"><i class="bi bi-trash"></i></button>
              </div>
            </td>
          </tr>`;
      })
      .join("");

    container.innerHTML = `
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Borrower</th>
              <th>Contact</th>
              <th>Loans</th>
              <th>Total Lent</th>
              <th>Outstanding</th>
              <th class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;

    container.querySelectorAll(".edit-b-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.id);
        const found = borrowersCache.find((x) => x.id === id);
        if (found) openEditModal(found);
      });
    });

    container.querySelectorAll(".delete-b-btn").forEach((btn) => {
      btn.addEventListener("click", () => deleteBorrower(Number(btn.dataset.id)));
    });
  }

  function openCreateModal() {
    document.getElementById("borrower-modal-title").textContent = "Add Borrower";
    document.getElementById("b-id").value = "";
    document.getElementById("b-name").value = "";
    document.getElementById("b-phone").value = "";
    document.getElementById("b-email").value = "";
    document.getElementById("b-address").value = "";
    document.getElementById("b-notes").value = "";
    BorrowBack.openModal("borrower-modal");
  }

  function openEditModal(b) {
    document.getElementById("borrower-modal-title").textContent = "Edit Borrower";
    document.getElementById("b-id").value = b.id;
    document.getElementById("b-name").value = b.full_name || "";
    document.getElementById("b-phone").value = b.phone || "";
    document.getElementById("b-email").value = b.email || "";
    document.getElementById("b-address").value = b.address || "";
    document.getElementById("b-notes").value = b.notes || "";
    BorrowBack.openModal("borrower-modal");
  }

  async function deleteBorrower(id) {
    const ok = await BorrowBack.confirmDialog({
      title: "Delete Borrower",
      message:
        "Are you sure you want to delete this borrower? Borrowers with existing loans cannot be deleted.",
      confirmText: "Delete",
      danger: true,
    });
    if (!ok) return;

    try {
      const res = await BorrowBack.apiFetch(`/api/borrowers/${id}`, {
        method: "DELETE",
      });
      BorrowBack.showToast(res.message, "success");
      loadBorrowers();
    } catch (err) {
      BorrowBack.showToast(err.message, "danger");
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const addBtn = document.getElementById("add-borrower-btn");
    if (addBtn) addBtn.addEventListener("click", openCreateModal);

    const searchInput = document.getElementById("borrower-search");
    const filterSelect = document.getElementById("borrower-filter");
    if (searchInput) {
      let timer;
      searchInput.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(loadBorrowers, 220);
      });
    }
    if (filterSelect) filterSelect.addEventListener("change", loadBorrowers);

    const form = document.getElementById("borrower-form");
    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const id = document.getElementById("b-id").value;
        const btn = document.getElementById("b-submit-btn");
        BorrowBack.setButtonLoading(btn, true, "Saving...");
        const payload = {
          full_name: document.getElementById("b-name").value,
          phone: document.getElementById("b-phone").value,
          email: document.getElementById("b-email").value,
          address: document.getElementById("b-address").value,
          notes: document.getElementById("b-notes").value,
        };
        try {
          const url = id ? `/api/borrowers/${id}` : "/api/borrowers";
          const method = id ? "PUT" : "POST";
          const res = await BorrowBack.apiFetch(url, { method, body: payload });
          BorrowBack.showToast(res.message, "success");
          BorrowBack.closeModal("borrower-modal");
          loadBorrowers();
        } catch (err) {
          BorrowBack.showToast(err.message, "danger");
        } finally {
          BorrowBack.setButtonLoading(btn, false);
        }
      });
    }

    loadBorrowers();
  });
})();
