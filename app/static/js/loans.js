/* Loans listing, search/filter/sort, and Loan Detail repayments + confirmation */

(function () {
  "use strict";

  let loansCache = [];

  async function loadLoans() {
    const container = document.getElementById("loans-table-container");
    if (!container) return;

    const search = encodeURIComponent(document.getElementById("loan-search").value.trim());
    const status = encodeURIComponent(document.getElementById("loan-status-filter").value);
    const category = encodeURIComponent(document.getElementById("loan-category-filter").value);
    const sort = encodeURIComponent(document.getElementById("loan-sort").value);

    try {
      const res = await BorrowBack.apiFetch(
        `/api/loans?search=${search}&status=${status}&category=${category}&sort=${sort}`
      );
      loansCache = res.loans || [];
      renderLoansTable(loansCache);
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${BorrowBack.escapeHtml(err.message)}</div>`;
    }
  }

  function renderLoansTable(items) {
    const container = document.getElementById("loans-table-container");
    if (!items.length) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="empty-state-icon"><i class="bi bi-wallet2"></i></div>
          <h3>No matching loans</h3>
          <p>Create a new loan or adjust your search and filter criteria.</p>
          <button type="button" class="btn btn-primary" id="empty-add-loan-btn">Create Loan</button>
        </div>`;
      const btn = document.getElementById("empty-add-loan-btn");
      if (btn) btn.addEventListener("click", openCreateLoanModal);
      return;
    }

    const rows = items
      .map((l) => {
        const repayBtn =
          l.outstanding_paise > 0
            ? `<button type="button" class="btn btn-ghost btn-sm text-success quick-repay-btn" data-id="${l.id}" title="Record Repayment"><i class="bi bi-cash"></i></button>`
            : "";
        return `
          <tr>
            <td>
              <a href="/loans/${l.id}" class="fw-600">${BorrowBack.escapeHtml(l.borrower_name)}</a>
              <div class="text-muted" style="font-size: 12px;">${BorrowBack.escapeHtml(l.description)}</div>
            </td>
            <td>${BorrowBack.escapeHtml(l.category)}</td>
            <td>${BorrowBack.escapeHtml(l.loan_date)}</td>
            <td>${BorrowBack.escapeHtml(l.expected_repayment_date)}</td>
            <td>${BorrowBack.escapeHtml(l.principal_formatted)}</td>
            <td>${BorrowBack.escapeHtml(l.repaid_formatted)}</td>
            <td class="fw-600">${BorrowBack.escapeHtml(l.outstanding_formatted)}</td>
            <td>${BorrowBack.statusBadge(l.status)}</td>
            <td class="text-right">
              <div class="flex gap-2" style="justify-content: flex-end;">
                ${repayBtn}
                <a href="/loans/${l.id}" class="btn btn-ghost btn-sm" title="Open Details"><i class="bi bi-eye"></i></a>
                <button type="button" class="btn btn-ghost btn-sm edit-loan-btn" data-id="${l.id}" title="Edit"><i class="bi bi-pencil"></i></button>
                <button type="button" class="btn btn-ghost btn-sm delete-loan-btn text-danger" data-id="${l.id}" title="Delete"><i class="bi bi-trash"></i></button>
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
              <th>Borrower &amp; Purpose</th>
              <th>Category</th>
              <th>Lent On</th>
              <th>Due Date</th>
              <th>Principal</th>
              <th>Repaid</th>
              <th>Outstanding</th>
              <th>Status</th>
              <th class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;

    container.querySelectorAll(".quick-repay-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const loan = loansCache.find((x) => x.id === Number(btn.dataset.id));
        if (loan) openQuickRepayModal(loan);
      });
    });

    container.querySelectorAll(".edit-loan-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const loan = loansCache.find((x) => x.id === Number(btn.dataset.id));
        if (loan) openEditLoanModal(loan);
      });
    });

    container.querySelectorAll(".delete-loan-btn").forEach((btn) => {
      btn.addEventListener("click", () => deleteLoan(Number(btn.dataset.id), false));
    });
  }

  function openCreateLoanModal() {
    document.getElementById("loan-modal-title").textContent = "Create Loan";
    document.getElementById("l-id").value = "";
    document.getElementById("l-amount").value = "";
    document.getElementById("l-desc").value = "";
    document.getElementById("l-ref").value = "";
    document.getElementById("l-notes").value = "";
    BorrowBack.openModal("loan-modal");
  }

  function openEditLoanModal(loan) {
    document.getElementById("loan-modal-title").textContent = "Edit Loan";
    document.getElementById("l-id").value = loan.id;
    document.getElementById("l-borrower").value = loan.borrower_id;
    document.getElementById("l-amount").value = loan.principal_amount;
    document.getElementById("l-category").value = loan.category;
    document.getElementById("l-loan-date").value = loan.loan_date;
    document.getElementById("l-due-date").value = loan.expected_repayment_date;
    document.getElementById("l-method").value = loan.payment_method;
    document.getElementById("l-ref").value = loan.transaction_reference || "";
    document.getElementById("l-desc").value = loan.description || "";
    document.getElementById("l-notes").value = loan.notes || "";
    BorrowBack.openModal("loan-modal");
  }

  function openQuickRepayModal(loan) {
    document.getElementById("qr-loan-id").value = loan.id;
    document.getElementById("qr-loan-label").textContent =
      `${loan.borrower_name} — Outstanding: ${loan.outstanding_formatted}`;
    document.getElementById("qr-amount").value = loan.outstanding_amount;
    document.getElementById("qr-ref").value = "";
    document.getElementById("qr-notes").value = "";
    BorrowBack.openModal("quick-repay-modal");
  }

  async function deleteLoan(id, redirectAfter) {
    const ok = await BorrowBack.confirmDialog({
      title: "Delete Loan",
      message: "Delete this loan and all of its repayment records? This cannot be undone.",
      confirmText: "Delete Loan",
      danger: true,
    });
    if (!ok) return;

    try {
      const res = await BorrowBack.apiFetch(`/api/loans/${id}`, { method: "DELETE" });
      BorrowBack.showToast(res.message, "success");
      if (redirectAfter) {
        window.location.href = "/loans";
      } else {
        loadLoans();
      }
    } catch (err) {
      BorrowBack.showToast(err.message, "danger");
    }
  }

  function initListPage() {
    const addBtn = document.getElementById("add-loan-btn");
    if (addBtn) addBtn.addEventListener("click", openCreateLoanModal);

    ["loan-search", "loan-status-filter", "loan-category-filter", "loan-sort"].forEach(
      (id) => {
        const el = document.getElementById(id);
        if (!el) return;
        const evt = el.tagName === "INPUT" ? "input" : "change";
        let timer;
        el.addEventListener(evt, () => {
          clearTimeout(timer);
          timer = setTimeout(loadLoans, evt === "input" ? 220 : 0);
        });
      }
    );

    const loanForm = document.getElementById("loan-form");
    if (loanForm) {
      loanForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const id = document.getElementById("l-id").value;
        const btn = document.getElementById("l-submit-btn");
        BorrowBack.setButtonLoading(btn, true, "Saving...");
        const payload = {
          borrower_id: document.getElementById("l-borrower").value,
          amount: document.getElementById("l-amount").value,
          category: document.getElementById("l-category").value,
          loan_date: document.getElementById("l-loan-date").value,
          expected_repayment_date: document.getElementById("l-due-date").value,
          payment_method: document.getElementById("l-method").value,
          transaction_reference: document.getElementById("l-ref").value,
          description: document.getElementById("l-desc").value,
          notes: document.getElementById("l-notes").value,
        };
        try {
          const res = await BorrowBack.apiFetch(
            id ? `/api/loans/${id}` : "/api/loans",
            { method: id ? "PUT" : "POST", body: payload }
          );
          BorrowBack.showToast(res.message, "success");
          BorrowBack.closeModal("loan-modal");
          loadLoans();
        } catch (err) {
          BorrowBack.showToast(err.message, "danger");
        } finally {
          BorrowBack.setButtonLoading(btn, false);
        }
      });
    }

    const repayForm = document.getElementById("quick-repay-form");
    if (repayForm) {
      repayForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const loanId = document.getElementById("qr-loan-id").value;
        const btn = document.getElementById("qr-submit-btn");
        BorrowBack.setButtonLoading(btn, true, "Recording...");
        try {
          const res = await BorrowBack.apiFetch(`/api/loans/${loanId}/repayments`, {
            method: "POST",
            body: {
              amount: document.getElementById("qr-amount").value,
              repayment_date: document.getElementById("qr-date").value,
              payment_method: document.getElementById("qr-method").value,
              transaction_reference: document.getElementById("qr-ref").value,
              notes: document.getElementById("qr-notes").value,
            },
          });
          BorrowBack.showToast(res.message, "success");
          BorrowBack.closeModal("quick-repay-modal");
          loadLoans();
        } catch (err) {
          BorrowBack.showToast(err.message, "danger");
        } finally {
          BorrowBack.setButtonLoading(btn, false);
        }
      });
    }

    loadLoans();
  }

  function initDetailPage() {
    const ctx = window.LOAN_DETAIL_CONTEXT;
    if (!ctx) return;

    const openAddRepay = () => {
      document.getElementById("dr-modal-title").textContent = "Record Repayment";
      document.getElementById("dr-id").value = "";
      document.getElementById("dr-amount").value = ctx.outstandingAmount;
      document.getElementById("dr-ref").value = "";
      document.getElementById("dr-notes").value = "";
      BorrowBack.openModal("detail-repay-modal");
    };

    ["detail-add-repay-btn", "detail-add-repay-btn-2"].forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) btn.addEventListener("click", openAddRepay);
    });

    document.querySelectorAll(".edit-repay-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("dr-modal-title").textContent = "Edit / Correct Repayment";
        document.getElementById("dr-id").value = btn.dataset.id;
        document.getElementById("dr-amount").value = btn.dataset.amount;
        document.getElementById("dr-date").value = btn.dataset.date;
        document.getElementById("dr-method").value = btn.dataset.method;
        document.getElementById("dr-ref").value = btn.dataset.ref || "";
        document.getElementById("dr-notes").value = btn.dataset.notes || "";
        BorrowBack.openModal("detail-repay-modal");
      });
    });

    document.querySelectorAll(".delete-repay-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const ok = await BorrowBack.confirmDialog({
          title: "Delete Repayment",
          message: "Remove this repayment entry? The loan outstanding balance will recalculate automatically.",
          confirmText: "Delete",
          danger: true,
        });
        if (!ok) return;
        try {
          const res = await BorrowBack.apiFetch(`/api/repayments/${btn.dataset.id}`, {
            method: "DELETE",
          });
          BorrowBack.showToast(res.message, "success");
          window.location.reload();
        } catch (err) {
          BorrowBack.showToast(err.message, "danger");
        }
      });
    });

    const drForm = document.getElementById("detail-repay-form");
    if (drForm) {
      drForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const repayId = document.getElementById("dr-id").value;
        const btn = document.getElementById("dr-submit-btn");
        BorrowBack.setButtonLoading(btn, true, "Saving...");
        const payload = {
          amount: document.getElementById("dr-amount").value,
          repayment_date: document.getElementById("dr-date").value,
          payment_method: document.getElementById("dr-method").value,
          transaction_reference: document.getElementById("dr-ref").value,
          notes: document.getElementById("dr-notes").value,
        };
        try {
          const url = repayId
            ? `/api/repayments/${repayId}`
            : `/api/loans/${ctx.loanId}/repayments`;
          const res = await BorrowBack.apiFetch(url, {
            method: repayId ? "PUT" : "POST",
            body: payload,
          });
          BorrowBack.showToast(res.message, "success");
          window.location.reload();
        } catch (err) {
          BorrowBack.showToast(err.message, "danger");
          BorrowBack.setButtonLoading(btn, false);
        }
      });
    }

    const editBtn = document.getElementById("detail-edit-loan-btn");
    if (editBtn) {
      editBtn.addEventListener("click", () => BorrowBack.openModal("detail-edit-loan-modal"));
    }

    const delBtn = document.getElementById("detail-delete-loan-btn");
    if (delBtn) {
      delBtn.addEventListener("click", () => deleteLoan(ctx.loanId, true));
    }

    const editLoanForm = document.getElementById("detail-edit-loan-form");
    if (editLoanForm) {
      editLoanForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const btn = document.getElementById("el-submit-btn");
        BorrowBack.setButtonLoading(btn, true, "Updating...");
        try {
          const res = await BorrowBack.apiFetch(`/api/loans/${ctx.loanId}`, {
            method: "PUT",
            body: {
              borrower_id: document.getElementById("el-borrower").value,
              amount: document.getElementById("el-amount").value,
              category: document.getElementById("el-category").value,
              loan_date: document.getElementById("el-loan-date").value,
              expected_repayment_date: document.getElementById("el-due-date").value,
              payment_method: document.getElementById("el-method").value,
              transaction_reference: document.getElementById("el-ref").value,
              description: document.getElementById("el-desc").value,
              notes: document.getElementById("el-notes").value,
            },
          });
          BorrowBack.showToast(res.message, "success");
          window.location.reload();
        } catch (err) {
          BorrowBack.showToast(err.message, "danger");
          BorrowBack.setButtonLoading(btn, false);
        }
      });
    }

    const genBtn = document.getElementById("generate-conf-link-btn");
    if (genBtn) {
      genBtn.addEventListener("click", async () => {
        BorrowBack.setButtonLoading(genBtn, true, "Generating...");
        try {
          const res = await BorrowBack.apiFetch(
            `/api/loans/${ctx.loanId}/confirmation-link`,
            { method: "POST", body: {} }
          );
          document.getElementById("conf-link-input").value = res.confirmation_url;
          document.getElementById("conf-link-output").style.display = "block";
          BorrowBack.showToast("Confirmation link generated.", "success");
        } catch (err) {
          BorrowBack.showToast(err.message, "warning");
        } finally {
          BorrowBack.setButtonLoading(genBtn, false);
        }
      });
    }

    const copyBtn = document.getElementById("copy-conf-link-btn");
    if (copyBtn) {
      copyBtn.addEventListener("click", async () => {
        const input = document.getElementById("conf-link-input");
        try {
          await navigator.clipboard.writeText(input.value);
          BorrowBack.showToast("Confirmation link copied to clipboard.", "success");
        } catch (_) {
          input.select();
          document.execCommand("copy");
          BorrowBack.showToast("Confirmation link copied.", "success");
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (document.getElementById("loans-table-container")) initListPage();
    if (window.LOAN_DETAIL_CONTEXT) initDetailPage();
  });
})();
