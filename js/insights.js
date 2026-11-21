/**
 * MITS 360° - ROTATION INSIGHTS RENDERER
 * Institutional quantitative intelligence briefs, conviction ratings, and macro flow analysis
 */

class InsightsEngine {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    this.insightsData = null;
  }

  setData(data) {
    this.insightsData = data;
    this.render();
  }

  render() {
    if (!this.container || !this.insightsData) return;
    this.container.innerHTML = '';

    const categories = this.insightsData.categories || [];

    categories.forEach(cat => {
      const card = document.createElement('div');
      card.className = 'insight-card';

      let headerBadgeColor = '#00d2ff';
      if (cat.badge_color === 'green') headerBadgeColor = '#00c076';
      else if (cat.badge_color === 'amber') headerBadgeColor = '#f59e0b';
      else if (cat.badge_color === 'gold') headerBadgeColor = '#d4af37';

      let itemsHtml = '';

      if (cat.id === 'SECTOR_ROTATION_ALERTS') {
        // Macro pair rotation alerts
        itemsHtml = cat.alerts.map(alert => `
          <div class="insight-item">
            <div class="insight-item-top">
              <span class="insight-sector-tag">${alert.pair}</span>
              <span class="insight-conviction-badge" style="background:rgba(212,175,55,0.15); color:#f3ba2f; border:1px solid rgba(212,175,55,0.3);">
                ${alert.conviction}
              </span>
            </div>
            <div style="font-size:11px; color:#cbd5e1; margin-top:2px;">
              <span style="color:#ff4b55; font-weight:700;">OUTFLOW FROM:</span> ${alert.from_sectors.join(', ')} ➔
              <span style="color:#00c076; font-weight:700;">INFLOW TO:</span> ${alert.to_sectors.join(', ')}
            </div>
            <div class="insight-signal-desc" style="color:#00d2ff; margin-top:4px;">${alert.signal}</div>
            <p class="insight-body">${alert.summary}</p>
            <div class="insight-action-box">
              <strong>Institutional Strategy:</strong> ${alert.institutional_action}
            </div>
          </div>
        `).join('');
      } else {
        // Quadrant specific alerts
        itemsHtml = cat.alerts.map(alert => `
          <div class="insight-item">
            <div class="insight-item-top">
              <span class="insight-sector-tag">${alert.sector}</span>
              <span class="insight-conviction-badge" style="background:rgba(255,255,255,0.06); color:#ffffff; border:1px solid rgba(255,255,255,0.15);">
                ${alert.conviction}
              </span>
            </div>
            <div style="display:flex; justify-content:space-between; font-size:10px; color:#64748b; font-family:JetBrains Mono, monospace; margin-top:2px;">
              <span>Vector: <strong style="color:#e2e8f0;">${alert.heading_angle}</strong></span>
              <span>RS: <strong style="color:#f3ba2f;">${alert.rs_ratio.toFixed(2)}</strong> | Mom: <strong style="color:#38bdf8;">${alert.rs_momentum.toFixed(2)}</strong></span>
            </div>
            <div class="insight-signal-desc" style="margin-top:4px;">${alert.signal}</div>
            <p class="insight-body">${alert.summary}</p>
            <div class="insight-action-box">
              <strong>Institutional Action:</strong> ${alert.institutional_action}
            </div>
          </div>
        `).join('');
      }

      card.innerHTML = `
        <div class="insight-card-header">
          <span class="insight-title">${cat.title}</span>
          <span style="font-size:10px; font-weight:700; color:${headerBadgeColor}; font-family:JetBrains Mono, monospace; letter-spacing:0.04em;">
            ${cat.badge}
          </span>
        </div>
        <div style="display:flex; flex-direction:column; gap:10px;">
          ${itemsHtml}
        </div>
      `;

      this.container.appendChild(card);
    });
  }
}

// Global export for app.js
window.InsightsEngine = InsightsEngine;
