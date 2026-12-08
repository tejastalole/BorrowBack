/* Reports page Chart.js visualizations and date range controls */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const periodSel = document.getElementById("rep-period");
    const startInput = document.getElementById("rep-start");
    const endInput = document.getElementById("rep-end");

    function syncCustomDatesVisibility() {
      if (!periodSel || !startInput || !endInput) return;
      const isCustom = periodSel.value === "custom";
      startInput.style.display = isCustom ? "inline-block" : "none";
      endInput.style.display = isCustom ? "inline-block" : "none";
    }
    if (periodSel) {
      syncCustomDatesVisibility();
      periodSel.addEventListener("change", syncCustomDatesVisibility);
    }

    const data = window.REPORTS_DATA || { monthly: [], statusDistribution: {} };
    if (typeof Chart === "undefined") return;

    const trendCanvas = document.getElementById("reportsTrendChart");
    if (trendCanvas) {
      new Chart(trendCanvas.getContext("2d"), {
        type: "line",
        data: {
          labels: data.monthly.map((m) => m.label),
          datasets: [
            {
              label: "Money Lent",
              data: data.monthly.map((m) => m.lent),
              borderColor: "#635BFF",
              backgroundColor: "rgba(99, 91, 255, 0.12)",
              tension: 0.3,
              fill: true,
            },
            {
              label: "Repayments Received",
              data: data.monthly.map((m) => m.repaid),
              borderColor: "#16A34A",
              backgroundColor: "rgba(22, 163, 74, 0.10)",
              tension: 0.3,
              fill: true,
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

    const statusCanvas = document.getElementById("reportsStatusChart");
    if (statusCanvas) {
      const dist = data.statusDistribution || {};
      const labels = ["Pending", "Partially Paid", "Fully Paid", "Overdue"];
      const values = labels.map((k) => dist[k] || 0);
      const total = values.reduce((a, b) => a + b, 0);
      new Chart(statusCanvas.getContext("2d"), {
        type: "doughnut",
        data: {
          labels: total ? labels : ["No loans"],
          datasets: [
            {
              data: total ? values : [1],
              backgroundColor: total
                ? ["#F59E0B", "#635BFF", "#16A34A", "#EF4444"]
                : ["#CBD5E1"],
              borderWidth: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "62%",
          plugins: { legend: { position: "bottom" } },
        },
      });
    }
  });
})();
