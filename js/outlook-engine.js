/**
 * MITS 360° - SECTOR FORWARD OUTLOOK ENGINE (FRONTEND CONTROLLER)
 * Renders probabilistic forward relative strength and sector leadership across:
 * - 1 Week (5 trading sessions)
 * - 1 Month (20 trading sessions)
 * - 3 Months (60 trading sessions)
 */

class OutlookEngine {
  constructor(horizonsContainerId, tableBodyId, modalOverlayId, modalContentId) {
    this.horizonsContainer = document.getElementById(horizonsContainerId);
    this.tableBody = document.getElementById(tableBodyId);
    this.modalOverlay = document.getElementById(modalOverlayId);
    this.modalContent = document.getElementById(modalContentId);

    this.data = null;
    this.currentSort = 'composite_outlook_score';
    this.sortAsc = false;
    this.filterConviction = 'ALL';
    this.searchQuery = '';

    this.initModalEvents();
  }

  setData(outlookData) {
    if (!outlookData || !outlookData.horizons) {
      console.warn('[OutlookEngine] Invalid or missing forward outlook data.');
      return;
    }
    this.data = outlookData;
    this.renderHorizonCards();
    this.renderComparisonTable();
  }

  /**
   * Render the 3 Horizon Cards: 1W, 1M, 3M
   */
  renderHorizonCards() {
    if (!this.horizonsContainer || !this.data) return;

    const horizons = this.data.horizons;
    const horizonKeys = ['1W', '1M', '3M'];

    let html = '';

    horizonKeys.forEach(hKey => {
      const hData = horizons[hKey];
      if (!hData) return;

      const v = hData.validation_metrics || {};
      const top3 = hData.top_sectors || [];

      const hitRate = v.top3_hit_rate_pct != null ? `${v.top3_hit_rate_pct.toFixed(1)}%` : '--';
      const avgAlpha = v.avg_excess_return_pct != null ? `${v.avg_excess_return_pct > 0 ? '+' : ''}${v.avg_excess_return_pct.toFixed(2)}%` : '--';
      const dirAcc = v.directional_accuracy_pct != null ? `${v.directional_accuracy_pct.toFixed(1)}%` : '--';
      const alphaClass = (v.avg_excess_return_pct || 0) >= 0 ? 'text-green' : 'text-red';

      let topSectorsHtml = '';
      top3.forEach((s, idx) => {
        const score = s.score != null ? s.score.toFixed(1) : '--';
        const qClass = (s.quadrant || 'LEADING').toLowerCase();
        const confClass = (s.confidence || 'MODERATE').toLowerCase();

        topSectorsHtml += `
          <div class="outlook-top-sector-row" onclick="window.mitsApp?.showSectorOutlook('${s.symbol}')">
            <div class="top-sector-rank">#${idx + 1}</div>
            <div class="top-sector-info">
              <div class="top-sector-name-row">
                <span class="top-sector-sym">${s.symbol.replace('NIFTY ', '')}</span>
                <span class="quadrant-badge ${qClass}">${s.quadrant}</span>
              </div>
              <div class="top-sector-score-bar-wrap">
                <div class="score-bar-bg">
                  <div class="score-bar-fill" style="width: ${Math.min(100, Math.max(0, s.score || 50))}%;"></div>
                </div>
                <span class="score-val font-mono">${score}</span>
              </div>
            </div>
            <div class="top-sector-actions">
              <span class="confidence-pill ${confClass}">${s.confidence}</span>
              <button class="outlook-explain-btn" title="View Feature Breakdown" onclick="event.stopPropagation(); window.mitsApp?.showSectorOutlook('${s.symbol}', '${hKey}')">
                Explain ➔
              </button>
            </div>
          </div>
        `;
      });

      html += `
        <div class="outlook-horizon-card">
          <div class="horizon-card-header">
            <div class="horizon-title-wrap">
              <span class="horizon-badge font-mono">${hData.short_label}</span>
              <h3 class="horizon-title">${hData.name}</h3>
            </div>
            <span class="horizon-session-tag">${hData.horizon_sessions} Sessions</span>
          </div>

          <p class="horizon-desc">${hData.description}</p>

          <div class="horizon-stats-row">
            <div class="horizon-stat-item" title="Walk-Forward Top 3 Rotation Hit Rate">
              <span class="stat-label">Top 3 Hit Rate</span>
              <span class="stat-val font-mono text-cyan">${hitRate}</span>
            </div>
            <div class="horizon-stat-item" title="Average Top 3 Out-of-Sample Excess Alpha vs Nifty 500">
              <span class="stat-label">Avg Top 3 Alpha</span>
              <span class="stat-val font-mono ${alphaClass}">${avgAlpha}</span>
            </div>
            <div class="horizon-stat-item" title="Out-of-Sample Directional Classification Accuracy">
              <span class="stat-label">Direction Acc</span>
              <span class="stat-val font-mono">${dirAcc}</span>
            </div>
          </div>

          <div class="horizon-calibration-badge-wrap">
            <span class="calibration-gate-status uncalibrated" title="Probability Calibration Gate: Model passes scores directly (0-100) because statistical calibration noise threshold is active.">
              <span class="cal-dot"></span> Score Only (Uncalibrated)
            </span>
            <span class="matured-samples font-mono">${v.matured_training_samples || 0} OOS Samples</span>
          </div>

          <div class="top-sectors-container">
            <div class="top-sectors-header">
              <span>PROJECTED ROTATIONAL LEADERS</span>
              <span>OUTLOOK SCORE</span>
            </div>
            ${topSectorsHtml}
          </div>
        </div>
      `;
    });

    this.horizonsContainer.innerHTML = html;
  }

  /**
   * Render Consolidated Comparison Matrix Table
   */
  renderComparisonTable() {
    if (!this.tableBody || !this.data) return;

    let items = [...(this.data.consolidated_comparison || [])];

    // Filter by Conviction
    if (this.filterConviction !== 'ALL') {
      items = items.filter(x => x.overall_conviction === this.filterConviction);
    }

    // Filter by Search Query
    if (this.searchQuery) {
      const q = this.searchQuery.toUpperCase();
      items = items.filter(x => 
        (x.sector_name && x.sector_name.toUpperCase().includes(q)) ||
        (x.symbol && x.symbol.toUpperCase().includes(q)) ||
        (x.category && x.category.toUpperCase().includes(q))
      );
    }

    // Sorting
    items.sort((a, b) => {
      let vA = this.getSortValue(a, this.currentSort);
      let vB = this.getSortValue(b, this.currentSort);
      if (typeof vA === 'string') {
        return this.sortAsc ? vA.localeCompare(vB) : vB.localeCompare(vA);
      }
      return this.sortAsc ? (vA - vB) : (vB - vA);
    });

    if (items.length === 0) {
      this.tableBody.innerHTML = `
        <tr>
          <td colspan="8" style="text-align: center; padding: 28px; color: var(--text-muted);">
            No sector records match the selected conviction and search criteria.
          </td>
        </tr>
      `;
      return;
    }

    let html = '';
    items.forEach((s) => {
      const qClass = (s.current_quadrant || 'LEADING').toLowerCase();
      const o1w = s.outlook_1w || {};
      const o1m = s.outlook_1m || {};
      const o3m = s.outlook_3m || {};

      const convictionLabel = this.formatConviction(s.overall_conviction);
      const convictionClass = this.getConvictionClass(s.overall_conviction);

      html += `
        <tr class="outlook-matrix-row" onclick="window.mitsApp?.showSectorOutlook('${s.symbol}')">
          <td class="sec-col">
            <div class="sec-title-box">
              <span class="sec-name">${s.sector_name}</span>
              <span class="sec-cat font-mono">${s.symbol} · ${s.category}</span>
            </div>
          </td>
          <td>
            <span class="quadrant-badge ${qClass}">${s.current_quadrant}</span>
          </td>
          <td class="font-mono text-bright">
            ${s.composite_score != null ? s.composite_score.toFixed(1) : '--'}
          </td>
          <td>
            <div class="horizon-cell">
              <span class="score-badge rank-${o1w.rank || '-'}">#${o1w.rank || '--'}</span>
              <span class="score-num font-mono">${o1w.score != null ? o1w.score.toFixed(1) : '--'}</span>
              <span class="conf-dot ${(o1w.confidence || '').toLowerCase()}" title="Confidence: ${o1w.confidence}"></span>
            </div>
          </td>
          <td>
            <div class="horizon-cell">
              <span class="score-badge rank-${o1m.rank || '-'}">#${o1m.rank || '--'}</span>
              <span class="score-num font-mono">${o1m.score != null ? o1m.score.toFixed(1) : '--'}</span>
              <span class="conf-dot ${(o1m.confidence || '').toLowerCase()}" title="Confidence: ${o1m.confidence}"></span>
            </div>
          </td>
          <td>
            <div class="horizon-cell">
              <span class="score-badge rank-${o3m.rank || '-'}">#${o3m.rank || '--'}</span>
              <span class="score-num font-mono">${o3m.score != null ? o3m.score.toFixed(1) : '--'}</span>
              <span class="conf-dot ${(o3m.confidence || '').toLowerCase()}" title="Confidence: ${o3m.confidence}"></span>
            </div>
          </td>
          <td>
            <span class="conviction-tag ${convictionClass}">${convictionLabel}</span>
          </td>
          <td>
            <button class="matrix-action-btn" onclick="event.stopPropagation(); window.mitsApp?.showSectorOutlook('${s.symbol}')">
              Drivers ➔
            </button>
          </td>
        </tr>
      `;
    });

    this.tableBody.innerHTML = html;
  }

  getSortValue(item, key) {
    if (key === 'composite_outlook_score') return item.composite_outlook_score || 0;
    if (key === 'composite_score') return item.composite_score || 0;
    if (key === 'current_rs_ratio') return item.current_rs_ratio || 0;
    if (key === 'score_1w') return item.outlook_1w?.score || 0;
    if (key === 'score_1m') return item.outlook_1m?.score || 0;
    if (key === 'score_3m') return item.outlook_3m?.score || 0;
    if (key === 'sector_name') return item.sector_name || '';
    return 0;
  }

  formatConviction(tag) {
    if (tag === 'HIGH_CONVICTION_LEADER') return 'Leader (Strong)';
    if (tag === 'EMERGING_STRENGTH') return 'Emerging Strength';
    if (tag === 'NEUTRAL_CONSOLIDATION') return 'Consolidating';
    if (tag === 'RELATIVE_LAGGARD') return 'Relative Laggard';
    return tag || 'Neutral';
  }

  getConvictionClass(tag) {
    if (tag === 'HIGH_CONVICTION_LEADER') return 'conviction-leader';
    if (tag === 'EMERGING_STRENGTH') return 'conviction-emerging';
    if (tag === 'NEUTRAL_CONSOLIDATION') return 'conviction-neutral';
    if (tag === 'RELATIVE_LAGGARD') return 'conviction-laggard';
    return '';
  }

  setFilterConviction(conviction) {
    this.filterConviction = conviction;
    this.renderComparisonTable();
  }

  setSearchQuery(q) {
    this.searchQuery = q.trim();
    this.renderComparisonTable();
  }

  sortBy(key) {
    if (this.currentSort === key) {
      this.sortAsc = !this.sortAsc;
    } else {
      this.currentSort = key;
      this.sortAsc = false;
    }
    this.renderComparisonTable();
  }

  /**
   * Detail Explanation Modal / Slide-over Drawer
   */
  initModalEvents() {
    if (this.modalOverlay) {
      this.modalOverlay.addEventListener('click', (e) => {
        if (e.target === this.modalOverlay) {
          this.closeModal();
        }
      });
    }

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.modalOverlay && this.modalOverlay.classList.contains('active')) {
        this.closeModal();
      }
    });
  }

  showSectorDetail(symbol, focusHorizon = '1W') {
    if (!this.data || !this.modalContent || !this.modalOverlay) return;

    const matrix = this.data.consolidated_comparison || [];
    const secRow = matrix.find(s => s.symbol === symbol);
    if (!secRow) return;

    const horizons = this.data.horizons || {};
    const h1w = horizons['1W']?.sectors?.find(s => s.symbol === symbol) || {};
    const h1m = horizons['1M']?.sectors?.find(s => s.symbol === symbol) || {};
    const h3m = horizons['3M']?.sectors?.find(s => s.symbol === symbol) || {};

    const qClass = (secRow.current_quadrant || 'LEADING').toLowerCase();
    const convictionLabel = this.formatConviction(secRow.overall_conviction);
    const convictionClass = this.getConvictionClass(secRow.overall_conviction);

    const activeHData = focusHorizon === '3M' ? h3m : (focusHorizon === '1M' ? h1m : h1w);
    const activeExpl = activeHData.explanation || {};

    let html = `
      <div class="outlook-modal-header">
        <div class="modal-title-box">
          <div class="modal-badge-row">
            <span class="quadrant-badge ${qClass}">${secRow.current_quadrant}</span>
            <span class="conviction-tag ${convictionClass}">${convictionLabel}</span>
            <span class="modal-benchmark font-mono">Benchmark: NIFTY 500</span>
          </div>
          <h2 class="modal-sec-title">${secRow.sector_name} (${secRow.symbol})</h2>
          <span class="modal-sec-cat font-mono">${secRow.category}</span>
        </div>
        <button class="modal-close-btn" onclick="window.mitsApp?.closeOutlookModal()">×</button>
      </div>

      <div class="outlook-modal-body">
        <!-- Multi-Horizon Score Cards -->
        <div class="modal-horizon-pills-row">
          <div class="modal-horizon-pill ${focusHorizon === '1W' ? 'active' : ''}">
            <div class="m-pill-head">
              <span class="m-h-label">1W Outlook (5D)</span>
              <span class="m-h-rank">Rank #${h1w.rank || '--'}</span>
            </div>
            <div class="m-pill-score font-mono">${h1w.score != null ? h1w.score.toFixed(1) : '--'}</div>
            <span class="m-h-conf font-mono">Conf: ${h1w.confidence || 'MODERATE'}</span>
          </div>

          <div class="modal-horizon-pill ${focusHorizon === '1M' ? 'active' : ''}">
            <div class="m-pill-head">
              <span class="m-h-label">1M Outlook (20D)</span>
              <span class="m-h-rank">Rank #${h1m.rank || '--'}</span>
            </div>
            <div class="m-pill-score font-mono">${h1m.score != null ? h1m.score.toFixed(1) : '--'}</div>
            <span class="m-h-conf font-mono">Conf: ${h1m.confidence || 'MODERATE'}</span>
          </div>

          <div class="modal-horizon-pill ${focusHorizon === '3M' ? 'active' : ''}">
            <div class="m-pill-head">
              <span class="m-h-label">3M Outlook (60D)</span>
              <span class="m-h-rank">Rank #${h3m.rank || '--'}</span>
            </div>
            <div class="m-pill-score font-mono">${h3m.score != null ? h3m.score.toFixed(1) : '--'}</div>
            <span class="m-h-conf font-mono">Conf: ${h3m.confidence || 'MODERATE'}</span>
          </div>
        </div>

        <!-- 4 Explanatory Pillars -->
        <div class="modal-pillars-container">
          <div class="pillar-section-title">
            <span class="pillar-icon">⚡</span>
            QUANTITATIVE FACTOR DRIVERS (${focusHorizon} HORIZON)
          </div>

          <div class="pillar-card">
            <div class="pillar-header">
              <span class="pillar-tag rs">RELATIVE STRENGTH DRIVER</span>
              <span class="pillar-meta font-mono">RS-Ratio: ${secRow.current_rs_ratio}</span>
            </div>
            <p class="pillar-text">${activeExpl.rs_driver || 'Relative strength factor evaluation in progress.'}</p>
          </div>

          <div class="pillar-card">
            <div class="pillar-header">
              <span class="pillar-tag mom">RELATIVE MOMENTUM DRIVER</span>
              <span class="pillar-meta font-mono">RS-Momentum: ${secRow.current_rs_momentum}</span>
            </div>
            <p class="pillar-text">${activeExpl.momentum_driver || 'Relative momentum factor evaluation in progress.'}</p>
          </div>

          <div class="pillar-card">
            <div class="pillar-header">
              <span class="pillar-tag breadth">MARKET BREADTH DRIVER</span>
              <span class="pillar-meta font-mono">Composite Score: ${secRow.composite_score}</span>
            </div>
            <p class="pillar-text">${activeExpl.breadth_driver || 'Market breadth participation driver in progress.'}</p>
          </div>

          <div class="pillar-card highlight">
            <div class="pillar-header">
              <span class="pillar-tag horizon">HORIZON SYNTHESIS</span>
              <span class="pillar-meta font-mono">Conviction: ${convictionLabel}</span>
            </div>
            <p class="pillar-text">${activeExpl.horizon_synthesis || 'Comprehensive forward outlook evaluation.'}</p>
          </div>
        </div>

        <!-- Statistical Calibration & Leakage Prevention Notice -->
        <div class="modal-disclaimer-box">
          <div class="disclaimer-header">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
            METHODOLOGY & STRICT CAUSALITY DISCLOSURE
          </div>
          <p class="disclaimer-p">
            <strong>Leakage Prevention:</strong> Models enforce strict causal maturity (for prediction at session T, training samples at t require t + H &lt; T). No unripe future returns enter the parameter fitting pipeline.
          </p>
          <p class="disclaimer-p">
            <strong>Calibration Gating:</strong> Outlook Scores (0-100) are presented directly without misleading probability claims because out-of-sample Brier score noise thresholds exceed calibration tolerances.
          </p>
        </div>
      </div>
    `;

    this.modalContent.innerHTML = html;
    this.modalOverlay.classList.add('active');
    document.body.style.overflow = 'hidden';
  }

  closeModal() {
    if (this.modalOverlay) {
      this.modalOverlay.classList.remove('active');
    }
    document.body.style.overflow = '';
  }
}

window.OutlookEngine = OutlookEngine;
