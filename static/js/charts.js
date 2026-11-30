// Dashboard charts (Chart.js, vendored). Data comes from a json_script tag rendered by the server.
(function () {
  "use strict";
  const node = document.getElementById("chart-data");
  if (!node || !window.Chart) return;
  const d = JSON.parse(node.textContent);
  const css = getComputedStyle(document.documentElement);
  const brand = css.getPropertyValue("--brand-primary").trim() || "#004AAD";
  const accent = css.getPropertyValue("--brand-secondary").trim() || "#3BB54A";
  Chart.defaults.font.family = "Inter, system-ui, sans-serif";
  Chart.defaults.color = "#64748b";
  const traffic = document.getElementById("trafficChart");
  if (traffic) {
    const datasets = [];
    if (d.pageviews) datasets.push({ label: "Page views", data: d.pageviews, borderColor: brand, backgroundColor: brand + "22", fill: true, tension: .3, yAxisID: "y" });
    if (d.visitors) datasets.push({ label: "Unique visitors", data: d.visitors, borderColor: "#94a3b8", tension: .3, yAxisID: "y" });
    datasets.push({ label: "Leads", data: d.leads, type: "bar", backgroundColor: accent, yAxisID: d.pageviews ? "y1" : "y", borderRadius: 4 });
    new Chart(traffic, {
      type: "line", data: { labels: d.labels, datasets },
      options: { responsive: true, interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, ...(d.pageviews ? { y1: { beginAtZero: true, position: "right", grid: { drawOnChartArea: false }, ticks: { precision: 0 } } } : {}) } },
    });
  }
  const status = document.getElementById("statusChart");
  if (status && d.status && d.status.length) {
    new Chart(status, {
      type: "doughnut",
      data: { labels: d.status.map((s) => s.label), datasets: [{ data: d.status.map((s) => s.n), backgroundColor: [brand, "#0ea5e9", "#f59e0b", "#64748b", accent, "#111827"] }] },
      options: { plugins: { legend: { position: "bottom" } }, cutout: "62%" },
    });
  } else if (status) {
    status.replaceWith(Object.assign(document.createElement("p"), { className: "text-muted small", textContent: "No leads yet." }));
  }
})();
