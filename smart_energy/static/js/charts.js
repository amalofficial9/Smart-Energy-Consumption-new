// Draws every <div data-chart="id"> from the JSON in <script id="id">.
// Uses Chart.js when it loads; otherwise a small built-in canvas chart (offline demo).
(function () {
  const COLORS = ["#1f4e79", "#d9822b"];

  function withChartJs(canvas, data, type) {
    new Chart(canvas, {
      type: type,
      data: {
        labels: data.labels,
        datasets: data.series.map((s, i) => ({
          label: s.label, data: s.values, borderColor: COLORS[i], backgroundColor: COLORS[i],
          borderDash: i === 1 ? [6, 4] : [], pointRadius: 2, tension: 0.2
        }))
      },
      options: { maintainAspectRatio: false, scales: { y: { beginAtZero: true } } }
    });
  }

  function builtIn(canvas, data, type) {
    const w = canvas.parentElement.clientWidth, h = canvas.parentElement.clientHeight;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = w * ratio; canvas.height = h * ratio;
    const c = canvas.getContext("2d");
    c.scale(ratio, ratio);
    c.font = "11px sans-serif";
    const left = 42, right = 8, top = 22, bottom = 22;
    const values = data.series.flatMap(s => s.values).filter(v => v !== null);
    const max = (Math.max(...values, 0) || 1) * 1.1;
    const count = data.labels.length, step = (w - left - right) / Math.max(count, 1);
    const x = i => left + step * (i + 0.5);
    const y = v => top + (h - top - bottom) * (1 - v / max);
    c.strokeStyle = "#e1e7ee"; c.fillStyle = "#555"; c.textAlign = "right";
    for (let t = 0; t <= 4; t++) {
      const v = max * t / 4;
      c.beginPath(); c.moveTo(left, y(v)); c.lineTo(w - right, y(v)); c.stroke();
      c.fillText(v.toFixed(max < 10 ? 1 : 0), left - 5, y(v) + 4);
    }
    c.textAlign = "center";
    const every = Math.ceil(count / Math.max(Math.floor((w - left) / 95), 1));
    for (let i = 0; i < count; i += every) {
      const half = c.measureText(data.labels[i]).width / 2;
      c.fillText(data.labels[i], Math.min(Math.max(x(i), half), w - half), h - 6);
    }
    data.series.forEach((s, n) => {
      c.fillStyle = c.strokeStyle = COLORS[n];
      if (type === "bar") {
        s.values.forEach((v, i) => c.fillRect(x(i) - step * 0.35, y(v), step * 0.7, y(0) - y(v)));
      } else {
        c.lineWidth = 2; c.setLineDash(n === 1 ? [6, 4] : []); c.beginPath();
        let drawing = false;
        s.values.forEach((v, i) => {
          if (v === null) { drawing = false; return; }
          if (drawing) c.lineTo(x(i), y(v)); else c.moveTo(x(i), y(v));
          drawing = true;
        });
        c.stroke(); c.setLineDash([]);
      }
      c.fillRect(left + n * 100, 4, 12, 10);
      c.fillStyle = "#333"; c.textAlign = "left"; c.fillText(s.label, left + n * 100 + 17, 13);
    });
  }

  document.querySelectorAll("[data-chart]").forEach(box => {
    const data = JSON.parse(document.getElementById(box.dataset.chart).textContent);
    const type = box.dataset.type || "bar";
    const canvas = document.createElement("canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", data.series.map(s => s.label).join(" and ") + " chart");
    box.appendChild(canvas);
    if (window.Chart) withChartJs(canvas, data, type); else builtIn(canvas, data, type);
  });

  document.querySelectorAll("form[data-confirm]").forEach(form =>
    form.addEventListener("submit", e => { if (!confirm(form.dataset.confirm)) e.preventDefault(); }));
  document.querySelectorAll("[data-print]").forEach(b => b.addEventListener("click", () => window.print()));
})();
