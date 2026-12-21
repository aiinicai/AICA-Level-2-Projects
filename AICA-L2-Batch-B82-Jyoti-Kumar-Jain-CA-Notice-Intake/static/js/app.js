// Dashboard charts. Data comes from a JSON <script> block (CSP allows only same-origin scripts).
document.addEventListener("DOMContentLoaded", function () {
  var el = document.getElementById("chart-data");
  if (!el || typeof Chart === "undefined") return;
  var data = JSON.parse(el.textContent);
  function bar(id, src, label, horizontal) {
    var c = document.getElementById(id);
    if (!c) return;
    new Chart(c, {
      type: "bar",
      data: { labels: src.labels, datasets: [{ label: label, data: src.data, backgroundColor: "#4e79a7" }] },
      options: { indexAxis: horizontal ? "y" : "x", maintainAspectRatio: false,
                 plugins: { legend: { display: false } }, scales: { x: { ticks: { precision: 0 } }, y: { ticks: { precision: 0 } } } }
    });
  }
  bar("chart-status", data.status, "Tasks", true);
  bar("chart-partner", data.partner, "Tasks", false);
  var t = document.getElementById("chart-trend");
  if (t) {
    new Chart(t, {
      type: "line",
      data: { labels: data.trend.labels, datasets: [{ label: "Overdue at week end", data: data.trend.data,
              borderColor: "#e15759", backgroundColor: "#e15759", tension: 0.2 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
    });
  }
});
