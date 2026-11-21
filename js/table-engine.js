/**
 * MITS 360° - TABLE ENGINE
 * Institutional sortable, searchable Sector Ranking & Stock Leadership Tables
 */

class TableEngine {
  constructor(sectorTableBodyId, stockTableBodyId) {
    this.sectorTbody = document.getElementById(sectorTableBodyId);
    this.stockTbody = document.getElementById(stockTableBodyId);

    this.sectors = [];
    this.filteredSectors = [];
    this.sectorSortKey = 'current_rs_ratio';
    this.sectorSortAsc = false;
    this.sectorQuadrantFilter = 'ALL';
    this.sectorSearchQuery = '';

    this.stocks = [];
    this.filteredStocks = [];
    this.stockSortKey = 'rs_score';
    this.stockSortAsc = false;
    this.stockSectorFilter = 'ALL';
    this.stockSearchQuery = '';

    this.initEvents();
  }

  initEvents() {
    // Sector table column header sorting
    const sectorHeaders = document.querySelectorAll('#sectorRankingTable th[data-sort]');
    sectorHeaders.forEach(th => {
      th.addEventListener('click', () => {
        const key = th.getAttribute('data-sort');
        if (this.sectorSortKey === key) {
          this.sectorSortAsc = !this.sectorSortAsc;
        } else {
          this.sectorSortKey = key;
          this.sectorSortAsc = false;
        }
        this.updateHeaderSortIcons('#sectorRankingTable', key, this.sectorSortAsc);
        this.renderSectorTable();
      });
    });

    // Stock table column header sorting
    const stockHeaders = document.querySelectorAll('#stockLeadershipTable th[data-sort]');
    stockHeaders.forEach(th => {
      th.addEventListener('click', () => {
        const key = th.getAttribute('data-sort');
        if (this.stockSortKey === key) {
          this.stockSortAsc = !this.stockSortAsc;
        } else {
          this.stockSortKey = key;
          this.stockSortAsc = false;
        }
        this.updateHeaderSortIcons('#stockLeadershipTable', key, this.stockSortAsc);
        this.renderStockTable();
      });
    });
  }

  updateHeaderSortIcons(tableSelector, activeKey, isAsc) {
    const headers = document.querySelectorAll(`${tableSelector} th[data-sort]`);
    headers.forEach(h => {
      h.classList.remove('sort-asc', 'sort-desc');
      if (h.getAttribute('data-sort') === activeKey) {
        h.classList.add(isAsc ? 'sort-asc' : 'sort-desc');
      }
    });
  }

  setSectorsData(sectors) {
    this.sectors = [...sectors];
    this.updateFilterPillCounts();
    this.applySectorFilters();
  }

  updateFilterPillCounts() {
    const counts = {
      ALL: this.sectors.length,
      LEADING: this.sectors.filter(s => s.quadrant === 'LEADING').length,
      IMPROVING: this.sectors.filter(s => s.quadrant === 'IMPROVING').length,
      WEAKENING: this.sectors.filter(s => s.quadrant === 'WEAKENING').length,
      LAGGING: this.sectors.filter(s => s.quadrant === 'LAGGING').length
    };

    document.querySelectorAll('.filter-pill').forEach(pill => {
      const quad = pill.getAttribute('data-quadrant');
      if (counts[quad] !== undefined) {
        pill.textContent = `${quad} (${counts[quad]})`;
      }
    });
  }

  setStocksData(stocks) {
    this.stocks = [...stocks];
    this.applyStockFilters();
  }

  // Sector Table filtering & rendering
  filterSectorsByQuadrant(quadrant) {
    this.sectorQuadrantFilter = quadrant;
    this.applySectorFilters();
  }

  searchSectors(query) {
    this.sectorSearchQuery = query.toLowerCase().trim();
    this.applySectorFilters();
  }

  applySectorFilters() {
    let result = [...this.sectors];

    if (this.sectorQuadrantFilter !== 'ALL') {
      result = result.filter(s => s.quadrant.toUpperCase() === this.sectorQuadrantFilter.toUpperCase());
    }

    if (this.sectorSearchQuery) {
      result = result.filter(s =>
        s.id.toLowerCase().includes(this.sectorSearchQuery) ||
        s.symbol.toLowerCase().includes(this.sectorSearchQuery) ||
        s.name.toLowerCase().includes(this.sectorSearchQuery) ||
        s.category.toLowerCase().includes(this.sectorSearchQuery)
      );
    }

    // Sort
    result.sort((a, b) => {
      let valA, valB;
      if (this.sectorSortKey === '1w') {
        valA = a.performance['1W'];
        valB = b.performance['1W'];
      } else if (this.sectorSortKey === '1m') {
        valA = a.performance['1M'];
        valB = b.performance['1M'];
      } else if (this.sectorSortKey === 'breadth') {
        valA = a.breadth.pct_above_20dma !== null && a.breadth.pct_above_20dma !== undefined ? a.breadth.pct_above_20dma : (a.breadth.participation_score || 0);
        valB = b.breadth.pct_above_20dma !== null && b.breadth.pct_above_20dma !== undefined ? b.breadth.pct_above_20dma : (b.breadth.participation_score || 0);
      } else {
        valA = a[this.sectorSortKey] || 0;
        valB = b[this.sectorSortKey] || 0;
      }

      if (valA < valB) return this.sectorSortAsc ? -1 : 1;
      if (valA > valB) return this.sectorSortAsc ? 1 : -1;
      return 0;
    });

    this.filteredSectors = result;
    this.renderSectorTable();
  }

  getTrendIcon(heading) {
    // 0° = East (Right), 90° = South (Down), 180° = West (Left), 270° = North (Up)
    // Or standard compass angles:
    // 0-90 = North-East (Strong bullish acceleration)
    // 90-180 = South-East (Weakening rollover)
    // 180-270 = South-West (Lagging deterioration)
    // 270-360 = North-West (Bottom recovery)
    let icon = '↗';
    let color = '#00c076';

    if (heading >= 315 || heading < 45) {
      icon = '↗';
      color = '#00c076';
    } else if (heading >= 45 && heading < 135) {
      icon = '↘';
      color = '#f59e0b';
    } else if (heading >= 135 && heading < 225) {
      icon = '↙';
      color = '#ff4b55';
    } else {
      icon = '↖';
      color = '#00b4d8';
    }

    return `<span style="color:${color}; font-size:14px; font-weight:bold;">${icon}</span> <span style="font-size:10px; color:#64748b; font-family:JetBrains Mono, monospace;">${heading}°</span>`;
  }

  renderSectorTable() {
    if (!this.sectorTbody) return;
    this.sectorTbody.innerHTML = '';

    if (this.filteredSectors.length === 0) {
      const msg = this.sectorSearchQuery
        ? `No matching sectors found for query "${this.sectorSearchQuery}"`
        : `No sectors currently classified in the ${this.sectorQuadrantFilter} quadrant for this session.`;
      this.sectorTbody.innerHTML = `<tr><td colspan="10" style="text-align:center; padding:28px 16px; color:#64748b; font-size:12px; font-family:JetBrains Mono, monospace;">${msg}</td></tr>`;
      return;
    }

    this.filteredSectors.forEach((sector, idx) => {
      const tr = document.createElement('tr');
      const quadClass = sector.quadrant.toLowerCase();
      const w1 = sector.performance['1W'];
      const m1 = sector.performance['1M'];
      
      const formatCell = (val) => {
        if (val === null || val === undefined) return '<span style="color:#64748b; font-size:10px;">N/A</span>';
        const color = val >= 0 ? '#00c076' : '#ff4b55';
        const sign = val >= 0 ? '+' : '';
        return `<span style="color:${color}; font-weight:600;">${sign}${val.toFixed(2)}%</span>`;
      };

      const breadthVal = sector.breadth.pct_above_20dma !== null && sector.breadth.pct_above_20dma !== undefined
        ? sector.breadth.pct_above_20dma
        : (sector.breadth.participation_score || 0);

      let breadthFillColor = '#00c076';
      if (breadthVal < 40) breadthFillColor = '#ff4b55';
      else if (breadthVal < 65) breadthFillColor = '#f59e0b';

      tr.innerHTML = `
        <td style="font-family:JetBrains Mono, monospace; color:#64748b; font-size:11px;">#${idx + 1}</td>
        <td>
          <div style="display:flex; align-items:center; gap:8px;">
            <span class="status-dot ${quadClass}"></span>
            <div>
              <strong style="color:#ffffff;">${sector.name}</strong>
              <div style="font-size:10px; color:#64748b; font-family:JetBrains Mono, monospace;">${sector.symbol} · ${sector.category}</div>
            </div>
          </div>
        </td>
        <td><span class="badge-quadrant ${quadClass}">${sector.quadrant}</span></td>
        <td class="font-mono text-right" style="color:#f3ba2f; font-weight:700;">${sector.current_rs_ratio.toFixed(2)}</td>
        <td class="font-mono text-right" style="color:#38bdf8; font-weight:700;">${sector.current_rs_momentum.toFixed(2)}</td>
        <td>
          <div class="breadth-meter-box" title="Sector Breadth: ${breadthVal}% constituents > 20 DMA">
            <div class="breadth-progress-bg">
              <div class="breadth-progress-fill" style="width:${breadthVal}%; background-color:${breadthFillColor};"></div>
            </div>
            <span class="font-mono" style="font-size:11px; color:#ffffff;">${breadthVal}%</span>
          </div>
        </td>
        <td class="font-mono text-right">${formatCell(w1)}</td>
        <td class="font-mono text-right">${formatCell(m1)}</td>
        <td class="text-center">${this.getTrendIcon(sector.rotation_heading)}</td>
        <td class="text-right">
          <button class="btn-secondary" style="padding:3px 8px; font-size:10px;">
            Inspect →
          </button>
        </td>
      `;

      tr.style.cursor = 'pointer';
      tr.addEventListener('click', () => {
        document.dispatchEvent(new CustomEvent('sectorSelected', { detail: sector }));
      });

      this.sectorTbody.appendChild(tr);
    });
  }

  // Stock Leadership Table filtering & rendering
  filterStocksBySector(sectorId) {
    this.stockSectorFilter = sectorId;
    this.applyStockFilters();
  }

  searchStocks(query) {
    this.stockSearchQuery = query.toLowerCase().trim();
    this.applyStockFilters();
  }

  applyStockFilters() {
    let result = [...this.stocks];

    if (this.stockSectorFilter !== 'ALL') {
      result = result.filter(s => s.sector_id === this.stockSectorFilter);
    }

    if (this.stockSearchQuery) {
      result = result.filter(s =>
        s.symbol.toLowerCase().includes(this.stockSearchQuery) ||
        s.name.toLowerCase().includes(this.stockSearchQuery) ||
        s.sector_name.toLowerCase().includes(this.stockSearchQuery)
      );
    }

    // Sort
    result.sort((a, b) => {
      let valA = a[this.stockSortKey] || 0;
      let valB = b[this.stockSortKey] || 0;
      if (valA < valB) return this.stockSortAsc ? -1 : 1;
      if (valA > valB) return this.stockSortAsc ? 1 : -1;
      return 0;
    });

    this.filteredStocks = result;
    this.renderStockTable();
  }

  renderStockTable() {
    if (!this.stockTbody) return;
    this.stockTbody.innerHTML = '';

    if (this.filteredStocks.length === 0) {
      this.stockTbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:24px; color:#64748b;">No matching stocks found</td></tr>`;
      return;
    }

    this.filteredStocks.forEach((stock, idx) => {
      const tr = document.createElement('tr');
      const d1Color = stock.change_1d >= 0 ? '#00c076' : '#ff4b55';
      const w1Color = stock.change_1w >= 0 ? '#00c076' : '#ff4b55';

      let statusBadgeColor = '#d4af37';
      if (stock.leadership_status.includes('LEADER') || stock.leadership_status.includes('RUNNER')) {
        statusBadgeColor = '#00c076';
      } else if (stock.leadership_status.includes('WEAK') || stock.leadership_status.includes('LAGGING')) {
        statusBadgeColor = '#ff4b55';
      }

      tr.innerHTML = `
        <td style="font-family:JetBrains Mono, monospace; color:#64748b; font-size:11px;">#${idx + 1}</td>
        <td>
          <div>
            <strong style="color:#ffffff; font-family:JetBrains Mono, monospace;">${stock.symbol}</strong>
            <div style="font-size:10px; color:#64748b;">${stock.name}</div>
          </div>
        </td>
        <td><span style="font-size:11px; color:#94a3b8; font-family:JetBrains Mono, monospace;">${stock.sector_name}</span></td>
        <td class="font-mono text-right" style="color:#ffffff; font-weight:700;">₹${stock.price.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
        <td class="font-mono text-right" style="color:${d1Color}; font-weight:600;">${stock.change_1d >= 0 ? '+' : ''}${stock.change_1d.toFixed(2)}%</td>
        <td class="font-mono text-right" style="color:#f3ba2f; font-weight:700;">${stock.rs_score.toFixed(1)}</td>
        <td class="font-mono text-right" style="color:#38bdf8; font-weight:700;">${stock.momentum_score.toFixed(1)}</td>
        <td>
          <div style="font-size:11px; color:#e2e8f0;">${stock.volume_trend}</div>
          <div style="font-size:10px; color:#64748b; font-family:JetBrains Mono, monospace;">${stock.volume_ratio_20d}x 20D Avg</div>
        </td>
        <td>
          <span style="font-size:10px; font-weight:700; color:${statusBadgeColor}; background:rgba(255,255,255,0.05); padding:2px 8px; border-radius:3px; border:1px solid rgba(255,255,255,0.1); font-family:JetBrains Mono, monospace;">
            ${stock.leadership_status}
          </span>
        </td>
      `;

      this.stockTbody.appendChild(tr);
    });
  }

  exportToCSV() {
    let csv = 'Rank,Sector,Symbol,Quadrant,RS_Ratio,RS_Momentum,Breadth_50DMA_Pct,1W_Return_Pct,1M_Return_Pct,Heading_Deg\n';
    this.filteredSectors.forEach((s, idx) => {
      csv += `"${idx + 1}","${s.name}","${s.symbol}","${s.quadrant}",${s.current_rs_ratio},${s.current_rs_momentum},${s.breadth.pct_above_50dma},${s.performance['1W']},${s.performance['1M']},${s.rotation_heading}\n`;
    });

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `MITS_360_Sector_Rotation_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }
}

// Global export for app.js
window.TableEngine = TableEngine;
