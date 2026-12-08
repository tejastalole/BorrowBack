/* Repayments page interactions */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    ["open-repay-modal-btn", "empty-repay-btn"].forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) btn.addEventListener("click", () => BorrowBack.openModal("repayment-modal"));
    });

    const loanSel = document.getElementById("rep-loan");
    if (loanSel) {
      loanSel.addEventListener("change", () => {
        const opt = loanSel.options[loanSel.selectedIndex];
        if (opt && opt.dataset.outstanding) {
          document.getElementById("rep-amount").value = opt.dataset.outstanding;
        }
      });
    }

    const form = document.getElementById("repayment-form");
    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const loanId = document.getElementById("rep-loan").value;
        const btn = document.getElementById("rep-submit-btn");
        BorrowBack.setButtonLoading(btn, true, "Saving...");
        try {
          const res = await BorrowBack.apiFetch(`/api/loans/${loanId}/repayments`, {
            method: "POST",
            body: {
              amount: document.getElementById("rep-amount").value,
              repayment_date: document.getElementById("rep-date").value,
              payment_method: document.getElementById("rep-method").value,
              transaction_reference: document.getElementById("rep-ref").value,
              notes: document.getElementById("rep-notes").value,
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

    document.querySelectorAll(".del-repay-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const ok = await BorrowBack.confirmDialog({
          title: "Delete Repayment",
          message: "Remove this repayment record and recalculate the loan balance?",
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
  });
})();
