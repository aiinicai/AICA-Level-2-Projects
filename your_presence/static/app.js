/* Your Presence — charts + installable app glue */
(function () {
  const charts = {};
  const ORDER = ['WFO', 'WFH', 'SL', 'LV', 'HOL'];

  function make(id, cfg) {
    const el = document.getElementById(id);
    if (!el || !window.Chart) return null;
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(el, cfg);
    return charts[id];
  }

  if (window.Chart) {
    Chart.defaults.font.family = 'Inter, system-ui, sans-serif';
    Chart.defaults.color = '#64748b';
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.tooltip.backgroundColor = '#0f172a';
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.maintainAspectRatio = false;
  }

  const grid = { color: '#eef1f6' };

  const YP = {
    monthLabel(ym) {
      const [y, m] = ym.split('-').map(Number);
      return new Date(y, m - 1, 1).toLocaleString('en', { month: 'short', year: 'numeric' });
    },

    /* data = {labels, series:{code:[]}, wfo_pct:[], meta:{code:{label,color}}} */
    stackedChart(id, data, opts = {}) {
      const mode = opts.mode || 'stack';
      const totals = data.labels.map((_, i) => ORDER.reduce((a, c) => a + (data.series[c][i] || 0), 0));
      const ds = ORDER.map(c => {
        const m = data.meta[c];
        let values = data.series[c];
        if (mode === 'share') values = values.map((v, i) => totals[i] ? +(100 * v / totals[i]).toFixed(1) : 0);
        return mode === 'line'
          ? { type: 'line', label: m.label, data: values, borderColor: m.color, backgroundColor: m.color, tension: .35, pointRadius: data.labels.length > 40 ? 0 : 3, borderWidth: 2.2 }
          : { type: 'bar', label: m.label, data: values, backgroundColor: m.color, borderRadius: 3, stack: 's', maxBarThickness: 46 };
      });
      if (opts.showPct && mode !== 'share') {
        ds.push({ type: 'line', label: 'Office share %', data: data.wfo_pct, yAxisID: 'y2', borderColor: '#0f172a', backgroundColor: '#0f172a',
          borderDash: [5, 4], tension: .35, pointRadius: 2, borderWidth: 2, spanGaps: true });
      }
      const scales = {
        x: { stacked: mode !== 'line', grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 12 } },
        y: { stacked: mode !== 'line', grid, beginAtZero: true, max: mode === 'share' ? 100 : undefined,
             title: { display: true, text: mode === 'share' ? '% of marked days' : 'Days' } },
      };
      if (opts.showPct && mode !== 'share') scales.y2 = { position: 'right', min: 0, max: 100, grid: { display: false }, ticks: { callback: v => v + '%' } };
      return make(id, {
        type: mode === 'line' ? 'line' : 'bar',
        data: { labels: data.labels, datasets: ds },
        options: { interaction: { mode: 'index', intersect: false }, scales,
          plugins: { legend: { position: 'bottom' },
            tooltip: { callbacks: { label: c => `${c.dataset.label}: ${c.formattedValue}${mode === 'share' || c.dataset.yAxisID === 'y2' ? '%' : ''}` } } } },
      });
    },

    pctChart(id, data) {
      return make(id, {
        type: 'line',
        data: { labels: data.labels, datasets: [
          { label: 'Office share %', data: data.wfo_pct, borderColor: '#4f46e5', backgroundColor: 'rgba(79,70,229,.12)', fill: true, tension: .35, pointRadius: data.labels.length > 40 ? 0 : 3, spanGaps: true },
          { label: 'Target 40%', data: data.labels.map(() => 40), borderColor: '#e11d48', borderDash: [6, 5], pointRadius: 0, borderWidth: 1.5 },
        ] },
        options: { interaction: { mode: 'index', intersect: false },
          scales: { x: { grid: { display: false }, ticks: { maxRotation: 0, maxTicksLimit: 12 } }, y: { min: 0, max: 100, grid, ticks: { callback: v => v + '%' } } },
          plugins: { legend: { position: 'bottom' } } },
      });
    },

    /* data = {labels, series:{team:[pct]}, colors:{team:color}} */
    teamChart(id, data) {
      const ds = Object.entries(data.series).map(([team, values]) => ({
        label: team, data: values, borderColor: data.colors[team] || '#64748b', backgroundColor: data.colors[team] || '#64748b',
        tension: .35, borderWidth: 2.4, pointRadius: data.labels.length > 40 ? 0 : 3, spanGaps: true,
      }));
      ds.push({ label: 'Target 40%', data: data.labels.map(() => 40), borderColor: '#94a3b8', borderDash: [6, 5], pointRadius: 0, borderWidth: 1.5 });
      return make(id, {
        type: 'line',
        data: { labels: data.labels, datasets: ds },
        options: { interaction: { mode: 'index', intersect: false },
          scales: { x: { grid: { display: false }, ticks: { maxRotation: 0, maxTicksLimit: 12 } }, y: { min: 0, max: 100, grid, ticks: { callback: v => v + '%' } } },
          plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { label: c => `${c.dataset.label}: ${c.formattedValue}%` } } } },
      });
    },

    /* per = [{label, count, holiday}] planned office headcount per working day */
    loadChart(id, per) {
      const colors = ['#4f46e5', '#0d9488', '#d97706', '#db2777', '#7c3aed'];  // Mon..Fri
      return make(id, {
        type: 'bar',
        data: { labels: per.map(p => p.label), datasets: [{
          label: 'Planned in office', data: per.map(p => p.count), borderRadius: 3, maxBarThickness: 18,
          backgroundColor: per.map(p => p.holiday ? '#e2e8f0' : colors[(new Date(p.day + 'T00:00').getDay() + 6) % 7]) }] },
        options: { plugins: { legend: { display: false },
            tooltip: { callbacks: { label: c => per[c.dataIndex].holiday ? `Holiday: ${per[c.dataIndex].holiday}` : `${c.formattedValue} people in office` } } },
          scales: { x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 13 } }, y: { beginAtZero: true, grid } } },
      });
    },

    doughnut(id, labels, values, colors) {
      return make(id, {
        type: 'doughnut',
        data: { labels, datasets: [{ data: values, backgroundColor: colors, borderWidth: 3, borderColor: '#fff', hoverOffset: 6 }] },
        options: { cutout: '66%', plugins: { legend: { position: 'right' } } },
      });
    },

    sparkBar(id, labels, values, color) {
      return make(id, {
        type: 'bar',
        data: { labels, datasets: [{ data: values, backgroundColor: values.map((_, i) => i === values.length - 1 ? color : color + '55'), borderRadius: 4 }] },
        options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => `${c.formattedValue} defaulters` } } },
          scales: { x: { display: false }, y: { display: false, beginAtZero: true } } },
      });
    },
  };
  window.YP = YP;

  /* ---- installable app (PWA) */
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
  }
  let deferred;
  window.addEventListener('beforeinstallprompt', e => {
    e.preventDefault();
    deferred = e;
    const b = document.getElementById('installBtn');
    if (b) b.hidden = false;
  });
  document.addEventListener('click', async e => {
    const b = e.target.closest('#installBtn');
    if (!b || !deferred) return;
    deferred.prompt();
    await deferred.userChoice;
    deferred = null;
    b.hidden = true;
  });

  /* auto-dismiss success toasts */
  setTimeout(() => document.querySelectorAll('.toast.success').forEach(t => t.remove()), 5000);
})();
