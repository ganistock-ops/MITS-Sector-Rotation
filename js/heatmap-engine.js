/**
 * MITS 360° - SECTOR PERFORMANCE HEATMAP ENGINE
 * Interactive multi-timeframe matrix with quantitative color grading
 */

class HeatmapEngine {
  constructor(tableBodyId, sortSelectId, modeToggleId) {
    this.tableBody = document.getElementById(tableBodyId);
    this.sortSelect = document.getElementById(sortSelectId);
    this.modeToggle = document.getElementById(modeToggleId);

    this.sectors = [];
    this.currentSort = '1W'; // default sort column
    this.sortAscending = false;
    this.viewMode = 'ABS'; // 'ABS' = Absolute Return %, 'ALPHA' = Relative Return vs Benchmark

    // Demo benchmark performance baseline for NIFTY 500
    this.benchmarkReturns = {
      '1D': 0.35,
      '1W': 1.10,
      '1M': 2.40,
      '3M': 6.20,
      '6M': 11.50,
      '1Y': 24.80
    };

    this.initEvents();
  }

  initEvents() {
    if (this.sortSelect) {
      this.sortSelect.addEventListener('change', (e) => {
        this.currentSort = e.target.value;
        this.render();
      });
    }

    if (this.modeToggle) {
      this.modeToggle.addEventListener('change', (e) => {
        this.viewMode = e.target.checked ? 'ALPHA' : 'ABS';
        this.render();
      });
    }
  }

  setData(sectors) {
    this.sectors = [...sectors];
    this.render();
  }

  getHeatClass(val) {
    if (val === null || val === undefined) return 'heat-neutral';
    if (val >= 5.0) return 'heat-pos-4';
    if (val >= 2.5) return 'heat-pos-3';
    if (val >= 1.0) return 'heat-pos-2';
    if (val > 0.0) return 'heat-pos-1';
    if (val === 0.0) return 'heat-neutral';
    if (val > -1.0) return 'heat-neg-1';
    if (val > -2.5) return 'heat-neg-2';
    if (val > -5.0) return 'heat-neg-3';
    return 'heat-neg-4';
  }

  formatVal(val) {
    if (val === null || val === undefined) return '<span style="color:#64748b; font-size:10px; font-weight:normal;">N/A</span>';
    const sign = val > 0 ? '+' : '';
    return `${sign}${val.toFixed(2)}%`;
  }

  render() {
    if (!this.tableBody || !this.sectors.length) return;

    // Sort sectors by current sort column
    const sorted = [...this.sectors].sort((a, b) => {
      let valA = a.performance[this.currentSort];
      let valB = b.performance[this.currentSort];

      if (valA === null || valA === undefined) valA = -9999;
      if (valB === null || valB === undefined) valB = -9999;

      if (this.viewMode === 'ALPHA' && this.benchmarkReturns) {
        const bA = this.benchmarkReturns[this.currentSort] || 0;
        const bB = this.benchmarkReturns[this.currentSort] || 0;
        if (valA !== -9999) valA -= bA;
        if (valB !== -9999) valB -= bB;
      }

      return this.sortAscending ? valA - valB : valB - valA;
    });

    this.tableBody.innerHTML = '';

    sorted.forEach((sector, index) => {
      const tr = document.createElement('tr');
      tr.style.cursor = 'pointer';
      tr.addEventListener('click', () => {
        document.dispatchEvent(new CustomEvent('sectorSelected', { detail: sector }));
      });

      const getVal = (period) => {
        let raw = sector.performance[period];
        if (raw === null || raw === undefined) return null;
        if (this.viewMode === 'ALPHA' && this.benchmarkReturns) {
          const bVal = this.benchmarkReturns[period];
          if (bVal !== null && bVal !== undefined) {
            raw -= bVal;
          } else {
            return null;
          }
        }
        return raw;
      };

      const val1D = getVal('1D');
      const val1W = getVal('1W');
      const val1M = getVal('1M');
      const val3M = getVal('3M');
      const val6M = getVal('6M');
      const val1Y = getVal('1Y');

      const quadClass = sector.quadrant.toLowerCase();

      tr.innerHTML = `
        <td style="font-family:JetBrains Mono, monospace; color:#64748b; font-size:11px; width:40px;">#${index + 1}</td>
        <td>
          <div class="heatmap-sector-cell">
            <span class="status-dot ${quadClass}"></span>
            <div>
              <strong style="color:#ffffff;">${sector.name}</strong>
              <div style="font-size:10px; color:#64748b; font-family:JetBrains Mono, monospace;">${sector.symbol} · ${sector.market_cap_weight_pct}% Weight</div>
            </div>
          </div>
        </td>
        <td><span class="badge-quadrant ${quadClass}">${sector.quadrant}</span></td>
        <td><span class="heatmap-cell-val ${this.getHeatClass(val1D)}">${this.formatVal(val1D)}</span></td>
        <td><span class="heatmap-cell-val ${this.getHeatClass(val1W)}">${this.formatVal(val1W)}</span></td>
        <td><span class="heatmap-cell-val ${this.getHeatClass(val1M)}">${this.formatVal(val1M)}</span></td>
        <td><span class="heatmap-cell-val ${this.getHeatClass(val3M)}">${this.formatVal(val3M)}</span></td>
        <td><span class="heatmap-cell-val ${this.getHeatClass(val6M)}">${this.formatVal(val6M)}</span></td>
        <td><span class="heatmap-cell-val ${this.getHeatClass(val1Y)}">${this.formatVal(val1Y)}</span></td>
      `;

      this.tableBody.appendChild(tr);
    });
  }
}

// Global export for app.js
window.HeatmapEngine = HeatmapEngine;
