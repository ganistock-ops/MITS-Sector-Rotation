/**
 * MITS 360° - SECTOR DETAIL DRAWER / MODAL CONTROLLER
 * Slide-over deep dive into constituent breadth, RS trajectory, and stock leadership
 */

class DetailModal {
  constructor(overlayId, drawerId) {
    this.overlay = document.getElementById(overlayId);
    this.drawer = document.getElementById(drawerId);
    this.currentSector = null;
    this.sectors = [];

    this.initEvents();
  }

  initEvents() {
    // Listen for custom sectorSelected event from RRG, table, heatmap, or leadership cards
    document.addEventListener('sectorSelected', (e) => {
      this.open(e.detail);
    });

    // Close when clicking overlay backdrop
    if (this.overlay) {
      this.overlay.addEventListener('click', (e) => {
        if (e.target === this.overlay) {
          this.close();
        }
      });
    }

    // Keyboard ESC to close
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.isOpen()) {
        this.close();
      }
    });
  }

  setSectors(sectors) {
    this.sectors = sectors;
  }

  isOpen() {
    return this.overlay && this.overlay.classList.contains('active');
  }

  open(sector) {
    this.currentSector = sector;
    this.render();
    if (this.overlay) {
      this.overlay.classList.add('active');
      document.body.style.overflow = 'hidden';
    }
  }

  close() {
    if (this.overlay) {
      this.overlay.classList.remove('active');
      document.body.style.overflow = '';
    }
  }

  render() {
    if (!this.drawer || !this.currentSector) return;
    const s = this.currentSector;
    const quadClass = s.quadrant.toLowerCase();

    this.drawer.innerHTML = `
      <div class="drawer-header">
        <div class="drawer-title-group">
          <div style="display:flex; align-items:center; gap:8px;">
            <span class="status-dot ${quadClass}"></span>
            <span class="drawer-symbol">${s.symbol}</span>
            <span class="badge-quadrant ${quadClass}">${s.quadrant}</span>
          </div>
          <span class="drawer-name">${s.name} · ${s.category}</span>
        </div>
        <button class="drawer-close-btn" id="drawerCloseBtn" title="Close Drawer (Esc)">
          ✕
        </button>
      </div>

      <div class="drawer-body">
        <!-- Key Metrics Cards Row -->
        <div class="drawer-kpi-row">
          <div class="drawer-kpi-item">
            <span class="drawer-kpi-label">RS-RATIO</span>
            <span class="drawer-kpi-val" style="color:#f3ba2f;">${s.current_rs_ratio.toFixed(2)}</span>
            <span style="font-size:10px; color:${s.change_rs_ratio_1w >= 0 ? '#00c076' : '#ff4b55'};">
              ${s.change_rs_ratio_1w >= 0 ? '+' : ''}${s.change_rs_ratio_1w} w/w
            </span>
          </div>
          <div class="drawer-kpi-item">
            <span class="drawer-kpi-label">RS-MOMENTUM</span>
            <span class="drawer-kpi-val" style="color:#38bdf8;">${s.current_rs_momentum.toFixed(2)}</span>
            <span style="font-size:10px; color:${s.change_rs_momentum_1w >= 0 ? '#00c076' : '#ff4b55'};">
              ${s.change_rs_momentum_1w >= 0 ? '+' : ''}${s.change_rs_momentum_1w} w/w
            </span>
          </div>
          <div class="drawer-kpi-item">
            <span class="drawer-kpi-label">CAP WEIGHT</span>
            <span class="drawer-kpi-val" style="color:#ffffff;">${s.market_cap_weight_pct}%</span>
            <span style="font-size:10px; color:#64748b;">NIFTY 500 Share</span>
          </div>
          <div class="drawer-kpi-item">
            <span class="drawer-kpi-label">SECTOR P/E</span>
            <span class="drawer-kpi-val" style="color:#ffffff;">${s.pe_ratio}x</span>
            <span style="font-size:10px; color:#64748b;">Trailing 12M</span>
          </div>
          <div class="drawer-kpi-item">
            <span class="drawer-kpi-label">52W HIGH PROXIMITY</span>
            <span class="drawer-kpi-val" style="color:#ffffff;">${s.proximity_52w_high_pct}%</span>
            <span style="font-size:10px; color:#64748b;">From 52-Week Peak</span>
          </div>
          <div class="drawer-kpi-item">
            <span class="drawer-kpi-label">ADVANCE / DECLINE</span>
            <span class="drawer-kpi-val" style="color:#00c076;">${s.advance_decline_ratio}</span>
            <span style="font-size:10px; color:#64748b;">Constituent Ratio</span>
          </div>
        </div>

        <!-- Relative Rotation Trajectory Mini-Chart -->
        <div class="drawer-chart-container">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong style="font-size:12px; text-transform:uppercase; color:#fff; letter-spacing:0.04em;">
              Historical Rotation Trail (5-Week Vector)
            </strong>
            <span style="font-size:11px; color:#d4af37; font-family:JetBrains Mono, monospace;">
              Vector: ${s.rotation_heading}° · Velocity: ${s.rotation_velocity}
            </span>
          </div>
          <canvas id="miniTrendCanvas" width="480" height="130" style="width:100%; height:130px; background:#0c111c; border-radius:4px;"></canvas>
          <div style="display:flex; justify-content:space-between; font-size:10px; color:#64748b; font-family:JetBrains Mono, monospace;">
            <span>T-4 (${s.historical_trail[0].date})</span>
            <span>T-2 (${s.historical_trail[2].date})</span>
            <span>T-0 (${s.historical_trail[4].date})</span>
          </div>
        </div>

        <!-- Sector Market Breadth Meters -->
        <div style="background:#131a29; border:1px solid #202b3f; border-radius:6px; padding:14px; display:flex; flex-direction:column; gap:10px;">
          <strong style="font-size:12px; text-transform:uppercase; color:#fff; letter-spacing:0.04em;">
            Market Breadth Diagnostics (% of Stocks Above DMAs)
          </strong>
          <div style="display:flex; flex-direction:column; gap:8px;">
            <div>
              <div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:3px;">
                <span style="color:#94a3b8;">Above 20-Day SMA (Short-Term Bias)</span>
                <strong style="color:#fff; font-family:JetBrains Mono, monospace;">${s.breadth.pct_above_20dma !== null ? s.breadth.pct_above_20dma + '%' : 'N/A'}</strong>
              </div>
              <div class="breadth-progress-bg">
                <div class="breadth-progress-fill" style="width:${s.breadth.pct_above_20dma || 0}%; background:${(s.breadth.pct_above_20dma || 0) >= 50 ? '#00c076' : '#ff4b55'};"></div>
              </div>
            </div>

            <div>
              <div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:3px;">
                <span style="color:#94a3b8;">Above 50-Day SMA (Medium-Term Health)</span>
                <strong style="color:${s.breadth.pct_above_50dma !== null ? '#fff' : '#64748b'}; font-family:JetBrains Mono, monospace;">
                  ${s.breadth.pct_above_50dma !== null ? s.breadth.pct_above_50dma + '%' : 'N/A (Req. 50 Sessions)'}
                </strong>
              </div>
              <div class="breadth-progress-bg">
                <div class="breadth-progress-fill" style="width:${s.breadth.pct_above_50dma || 0}%; background:${(s.breadth.pct_above_50dma || 0) >= 50 ? '#00c076' : '#ff4b55'};"></div>
              </div>
            </div>

            <div>
              <div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:3px;">
                <span style="color:#94a3b8;">Above 200-Day SMA (Primary Structural Trend)</span>
                <strong style="color:${s.breadth.pct_above_200dma !== null ? '#fff' : '#64748b'}; font-family:JetBrains Mono, monospace;">
                  ${s.breadth.pct_above_200dma !== null ? s.breadth.pct_above_200dma + '%' : 'N/A (Req. 200 Sessions)'}
                </strong>
              </div>
              <div class="breadth-progress-bg">
                <div class="breadth-progress-fill" style="width:${s.breadth.pct_above_200dma || 0}%; background:${(s.breadth.pct_above_200dma || 0) >= 50 ? '#00c076' : '#ff4b55'};"></div>
              </div>
            </div>
          </div>
        </div>

        <!-- Performance Across Horizons -->
        <div style="background:#131a29; border:1px solid #202b3f; border-radius:6px; padding:14px; display:flex; flex-direction:column; gap:8px;">
          <strong style="font-size:12px; text-transform:uppercase; color:#fff; letter-spacing:0.04em;">
            Performance Across Time Horizons
          </strong>
          <div style="display:grid; grid-template-columns:repeat(6, 1fr); gap:6px; text-align:center;">
            ${['1D', '1W', '1M', '3M', '6M', '1Y'].map(period => {
              const val = s.performance[period];
              if (val === null || val === undefined) {
                return `
                  <div style="background:#0c111c; border:1px solid #1e293b; border-radius:4px; padding:6px 4px;">
                    <span style="font-size:10px; color:#64748b; font-weight:700;">${period}</span>
                    <div style="font-family:JetBrains Mono, monospace; font-size:11px; font-weight:500; color:#64748b; margin-top:2px;">
                      N/A
                    </div>
                  </div>
                `;
              }
              const color = val >= 0 ? '#00c076' : '#ff4b55';
              return `
                <div style="background:#0c111c; border:1px solid #1e293b; border-radius:4px; padding:6px 4px;">
                  <span style="font-size:10px; color:#64748b; font-weight:700;">${period}</span>
                  <div style="font-family:JetBrains Mono, monospace; font-size:12px; font-weight:700; color:${color}; margin-top:2px;">
                    ${val >= 0 ? '+' : ''}${val.toFixed(2)}%
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <!-- Top Performing & Underperforming Stocks -->
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
          <div>
            <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
              <span style="color:#00c076; font-size:12px;">▲</span>
              <strong style="font-size:11px; text-transform:uppercase; color:#00c076;">Top Leaders</strong>
            </div>
            <div class="drawer-stock-list">
              ${s.top_performers.map(sym => `
                <div class="drawer-stock-row">
                  <strong style="font-family:JetBrains Mono, monospace; color:#fff;">${sym}</strong>
                  <span style="color:#00c076; font-family:JetBrains Mono, monospace; font-weight:700;">+ Outperformer</span>
                </div>
              `).join('')}
            </div>
          </div>

          <div>
            <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
              <span style="color:#ff4b55; font-size:12px;">▼</span>
              <strong style="font-size:11px; text-transform:uppercase; color:#ff4b55;">Lagging Constituents</strong>
            </div>
            <div class="drawer-stock-list">
              ${s.weak_performers.map(sym => `
                <div class="drawer-stock-row">
                  <strong style="font-family:JetBrains Mono, monospace; color:#fff;">${sym}</strong>
                  <span style="color:#ff4b55; font-family:JetBrains Mono, monospace; font-weight:700;">- Underperformer</span>
                </div>
              `).join('')}
            </div>
          </div>
        </div>

        <!-- Qualitative Institutional Thesis -->
        <div style="background:#131a29; border-left:3px solid #d4af37; border-radius:4px; padding:12px 14px; display:flex; flex-direction:column; gap:6px;">
          <strong style="font-size:11px; text-transform:uppercase; color:#d4af37; letter-spacing:0.04em;">
            Institutional Flow & Macro Commentary
          </strong>
          <div style="font-size:11px; color:#94a3b8; line-height:1.5;">
            <strong>Institutional Flow Regime:</strong> <span style="color:#fff;">${s.institutional_flow}</span><br/>
            <strong>Core Structural Drivers:</strong>
            <ul style="margin-left:16px; margin-top:4px; color:#cbd5e1;">
              ${s.key_drivers.map(d => `<li>${d}</li>`).join('')}
            </ul>
          </div>
        </div>
      </div>
    `;

    // Hook up close button
    const closeBtn = document.getElementById('drawerCloseBtn');
    if (closeBtn) {
      closeBtn.addEventListener('click', () => this.close());
    }

    // Render mini RS trajectory chart
    this.renderMiniChart(s.historical_trail);
  }

  renderMiniChart(trail) {
    const canvas = document.getElementById('miniTrendCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;

    ctx.clearRect(0, 0, w, h);

    // Padding
    const pX = 40;
    const pY = 20;

    // Draw reference line at 100
    ctx.strokeStyle = '#202b3f';
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);

    const yMid = h / 2;
    ctx.beginPath();
    ctx.moveTo(pX, yMid);
    ctx.lineTo(w - pX, yMid);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = '#64748b';
    ctx.font = '9px JetBrains Mono, monospace';
    ctx.fillText('100.0 (Base)', 4, yMid + 3);

    // Points for RS-Ratio (Gold line)
    const rsValues = trail.map(t => t.rs_ratio);
    const momValues = trail.map(t => t.rs_momentum);

    const minVal = Math.min(...rsValues, ...momValues, 97.0);
    const maxVal = Math.max(...rsValues, ...momValues, 103.0);
    const range = (maxVal - minVal) || 1;

    const getY = (val) => h - pY - ((val - minVal) / range) * (h - 2 * pY);
    const getX = (idx) => pX + (idx / (trail.length - 1)) * (w - 2 * pX);

    // Draw RS-Ratio Line (Gold)
    ctx.strokeStyle = '#d4af37';
    ctx.lineWidth = 2;
    ctx.beginPath();
    trail.forEach((t, i) => {
      const x = getX(i);
      const y = getY(t.rs_ratio);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Draw RS-Momentum Line (Cyan)
    ctx.strokeStyle = '#00d2ff';
    ctx.lineWidth = 2;
    ctx.beginPath();
    trail.forEach((t, i) => {
      const x = getX(i);
      const y = getY(t.rs_momentum);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Draw Nodes
    trail.forEach((t, i) => {
      const x = getX(i);
      // Gold dot for RS-Ratio
      ctx.fillStyle = '#d4af37';
      ctx.beginPath();
      ctx.arc(x, getY(t.rs_ratio), 3, 0, Math.PI * 2);
      ctx.fill();

      // Cyan dot for RS-Mom
      ctx.fillStyle = '#00d2ff';
      ctx.beginPath();
      ctx.arc(x, getY(t.rs_momentum), 3, 0, Math.PI * 2);
      ctx.fill();
    });

    // Legend at top-right
    ctx.fillStyle = '#d4af37';
    ctx.fillRect(w - 180, 8, 8, 8);
    ctx.fillStyle = '#e2e8f0';
    ctx.font = '10px JetBrains Mono, monospace';
    ctx.fillText('RS-Ratio', w - 168, 15);

    ctx.fillStyle = '#00d2ff';
    ctx.fillRect(w - 100, 8, 8, 8);
    ctx.fillStyle = '#e2e8f0';
    ctx.fillText('RS-Mom', w - 88, 15);
  }
}

// Global export for app.js
window.DetailModal = DetailModal;
