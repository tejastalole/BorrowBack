/* Dashboard Chart.js rendering and Quick Add Loan modal */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const data = window.DASHBOARD_DATA || { monthly: [], received: 0, outstanding: 0 };

    if (typeof Chart !== "undefined") {
      const monthlyCanvas = document.getElementById("dashboardMonthlyChart");
      if (monthlyCanvas) {
        new Chart(monthlyCanvas.getContext("2d"), {
          type: "bar",
          data: {
            labels: data.monthly.map((m) => m.label),
            datasets: [
              {
                label: "Lent",
                data: data.monthly.map((m) => m.lent),
                backgroundColor: "#635BFF",
                borderRadius: 6,
              },
              {
                label: "Received",
                data: data.monthly.map((m) => m.repaid),
                backgroundColor: "#16A34A",
                borderRadius: 6,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom" } },
            scales: { y: { beginAtZero: true } },
          },
        });
      }

      const repCanvas = document.getElementById("dashboardRepaymentChart");
      if (repCanvas) {
        const hasValues = (data.received || 0) > 0 || (data.outstanding || 0) > 0;
        new Chart(repCanvas.getContext("2d"), {
          type: "doughnut",
          data: {
            labels: hasValues ? ["Received", "Outstanding"] : ["No active balance"],
            datasets: [
              {
                data: hasValues ? [data.received, data.outstanding] : [1],
                backgroundColor: hasValues ? ["#16A34A", "#F59E0B"] : ["#CBD5E1"],
                borderWidth: 0,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "66%",
            plugins: { legend: { position: "bottom" } },
          },
        });
      }
    }

    const openBtn = document.getElementById("open-quick-loan-btn");
    if (openBtn) {
      openBtn.addEventListener("click", () => BorrowBack.openModal("quick-loan-modal"));
    }

    const form = document.getElementById("quick-loan-form");
    if (form) {
      form.addEventListener("submit", async function (e) {
        e.preventDefault();
        const btn = document.getElementById("ql-submit-btn");
        BorrowBack.setButtonLoading(btn, true, "Saving...");
        try {
          await BorrowBack.apiFetch("/api/loans", {
            method: "POST",
            body: {
              borrower_id: document.getElementById("ql-borrower").value,
              amount: document.getElementById("ql-amount").value,
              category: document.getElementById("ql-category").value,
              loan_date: document.getElementById("ql-loan-date").value,
              expected_repayment_date: document.getElementById("ql-due-date").value,
              payment_method: document.getElementById("ql-method").value,
              transaction_reference: document.getElementById("ql-ref").value,
              description: document.getElementById("ql-desc").value,
              notes: document.getElementById("ql-notes").value,
            },
          });
          BorrowBack.showToast("Loan created successfully.", "success");
          window.location.reload();
        } catch (err) {
          BorrowBack.showToast(err.message, "danger");
          BorrowBack.setButtonLoading(btn, false);
        }
      });
    }
  });
})();
