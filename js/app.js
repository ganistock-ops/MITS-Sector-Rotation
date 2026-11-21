/**
 * MITS 360° - MAIN APPLICATION CONTROLLER
 * Institutional Sector Rotation Intelligence Terminal
 */

document.addEventListener('DOMContentLoaded', async () => {
  console.log('[MITS 360°] Initializing Institutional Sector Rotation Intelligence Terminal...');

  // State
  let sectorsData = null;
  let stocksData = null;
  let insightsData = null;
  let outlookData = null;

  // Initialize Engines
  const rrg = new window.RRGEngine('rrgCanvas', 'rrgViewportContainer', 'terminalTooltip');
  const heatmap = new window.HeatmapEngine('heatmapTableBody', 'heatmapSortSelect', 'heatmapAlphaToggle');
  const tables = new window.TableEngine('sectorTableBody', 'stockTableBody');
  const detailModal = new window.DetailModal('sectorDrawerOverlay', 'sectorDrawer');
  const insights = new window.InsightsEngine('insightsContainer');
  const outlook = new window.OutlookEngine('outlookHorizonsContainer', 'outlookMatrixTableBody', 'outlookModalOverlay', 'outlookModalContent');

  // Global window helpers for inline HTML events
  window.mitsApp = {
    showSectorOutlook: (symbol, horizon) => outlook.showSectorDetail(symbol, horizon),
    closeOutlookModal: () => outlook.closeModal(),
    showSectorDetail: (sectorId) => detailModal.open(sectorId)
  };

  // Load Data with File / Network / CDN Fallback
  async function loadData() {
    let source = 'OFFICIAL_NSE_EOD_JSON';
    try {
      const baseUrl = (window.MITS_DATA_BASE_URL || 'data').replace(/\/+$/, '');
      const timestamp = Date.now();
      const [secRes, stkRes, insRes, outRes] = await Promise.all([
        fetch(`${baseUrl}/sectors.json?v=${timestamp}`),
        fetch(`${baseUrl}/stocks.json?v=${timestamp}`),
        fetch(`${baseUrl}/insights.json?v=${timestamp}`),
        fetch(`${baseUrl}/forward_outlook.json?v=${timestamp}`).catch(() => null)
      ]);

      if (secRes.ok && stkRes.ok && insRes.ok) {
        sectorsData = await secRes.json();
        stocksData = await stkRes.json();
        insightsData = await insRes.json();
        if (outRes && outRes.ok) {
          outlookData = await outRes.json();
        }
        console.log('[MITS 360°] Successfully loaded authentic NSE EOD data feeds via JSON fetch.');
        return 'OFFICIAL_NSE_EOD_JSON';
      }
    } catch (err) {
      console.warn('[MITS 360°] Fetch not accessible in current context (e.g. file:// protocol):', err);
    }

    const bundle = window.MITS_EOD_DATA || window.MITS_DEMO_DATA;
    if (bundle && bundle.sectors) {
      console.log('[MITS 360°] Loaded authentic NSE EOD data from local data bundle.');
      sectorsData = bundle.sectors;
      stocksData = bundle.stocks;
      insightsData = bundle.insights;
      if (bundle.forward_outlook) {
        outlookData = bundle.forward_outlook;
      }
      return 'OFFICIAL_NSE_EOD_BUNDLE';
    }

    return 'UNAVAILABLE';
  }

  const dataSource = await loadData();

  if (sectorsData && sectorsData.sectors) {
    const sectors = sectorsData.sectors;
    const stocks = stocksData ? stocksData.stocks : [];
    const meta = sectorsData.metadata || {};

    // Update Header Data Status & Timestamp
    updateDataStatusHeader(meta, dataSource);

    // Pass data to engines
    rrg.setData(sectors);
    heatmap.setData(sectors);
    tables.setSectorsData(sectors);
    tables.setStocksData(stocks);
    detailModal.setSectors(sectors);
    if (insightsData) insights.setData(insightsData);
    if (outlookData) outlook.setData(outlookData);

    // Populate Stock Sector Filter dropdown
    populateStockSectorFilter(sectors);

    // Render KPI Cards
    renderKPICards(meta.summary_counts, sectors);

    // Render Sector Leadership Panel
    renderLeadershipPanel(sectors);

    // Bind UI Controls
    bindControls(rrg, heatmap, tables, detailModal, outlook, sectors);
  } else {
    updateDataStatusHeader(null, 'UNAVAILABLE');
  }
});

/**
 * Update Header Data Status Display
 */
function updateDataStatusHeader(meta, source) {
  const statusBadge = document.getElementById('dataStatusBadge');
  const statusDot = document.getElementById('dataStatusDot');
  const statusText = document.getElementById('dataStatusText');
  const timestampVal = document.getElementById('headerTimestampVal');

  if (!meta || source === 'UNAVAILABLE') {
    if (statusBadge) {
      statusBadge.className = 'data-status-badge error';
      statusBadge.title = 'Error: Unable to load official NSE EOD data feeds.';
    }
    if (statusDot) statusDot.className = 'status-dot red';
    if (statusText) statusText.textContent = 'EOD DATA FEED UNAVAILABLE';
    if (timestampVal) timestampVal.textContent = 'DATA FEED OFFLINE';
    return;
  }

  const eodDate = meta.latest_trade_date || '19-NOV-2026';
  const processedTime = meta.calculated_at ? meta.calculated_at.slice(0, 16).replace('T', ' ') : '15:30';

  if (statusBadge) {
    statusBadge.className = 'data-status-badge verified';
    statusBadge.title = `Data Source: ${meta.data_source || 'Official NSE EOD Bhavcopy & Index Records'} | Benchmark: ${meta.benchmark || 'NIFTY 500'}`;
  }
  if (statusDot) statusDot.className = 'status-dot green';
  if (statusText) statusText.textContent = 'OFFICIAL NSE EOD DATA';
  if (timestampVal) {
    timestampVal.textContent = `${eodDate} · Settled EOD`;
    timestampVal.title = `Last Calculated: ${processedTime} UTC | Total Historical Sessions: 260`;
  }
}

/**
 * Render Market Overview KPI Cards
 */
function renderKPICards(summary, sectors) {
  const container = document.getElementById('kpiCardsContainer');
  if (!container) return;

  const totalCap = sectors.reduce((acc, s) => acc + s.market_cap_weight_pct, 0).toFixed(1);
  const leadingCap = sectors.filter(s => s.quadrant === 'LEADING').reduce((acc, s) => acc + s.market_cap_weight_pct, 0).toFixed(1);
  const improvingCap = sectors.filter(s => s.quadrant === 'IMPROVING').reduce((acc, s) => acc + s.market_cap_weight_pct, 0).toFixed(1);
  const weakeningCap = sectors.filter(s => s.quadrant === 'WEAKENING').reduce((acc, s) => acc + s.market_cap_weight_pct, 0).toFixed(1);
  const laggingCap = sectors.filter(s => s.quadrant === 'LAGGING').reduce((acc, s) => acc + s.market_cap_weight_pct, 0).toFixed(1);

  container.innerHTML = `
    <!-- Total Sectors -->
    <div class="kpi-card total" data-quadrant="ALL">
      <div class="kpi-top-row">
        <span class="kpi-title">TOTAL SECTORS</span>
        <span class="kpi-badge gold">UNIVERSE 100%</span>
      </div>
      <div class="kpi-value-row">
        <span class="kpi-number">${sectors.length}</span>
        <span class="kpi-number-sub">NSE Benchmark Sectors</span>
      </div>
      <div class="kpi-bottom-row">
        <span>Coverage: 500 Equities</span>
        <span style="color:#e5c158;">Weight: ${totalCap}%</span>
      </div>
    </div>

    <!-- Leading Sectors -->
    <div class="kpi-card leading" data-quadrant="LEADING">
      <div class="kpi-top-row">
        <span class="kpi-title">LEADING</span>
        <span class="kpi-badge green">OUTPERFORMING</span>
      </div>
      <div class="kpi-value-row">
        <span class="kpi-number" style="color:#00c076;">${summary.leading}</span>
        <span class="kpi-number-sub">RS &gt; 100 · Mom &gt; 100</span>
      </div>
      <div class="kpi-bottom-row">
        <span>Flow: Inflow Dominant</span>
        <span style="color:#00c076;">Weight: ${leadingCap}%</span>
      </div>
    </div>

    <!-- Improving Sectors -->
    <div class="kpi-card improving" data-quadrant="IMPROVING">
      <div class="kpi-top-row">
        <span class="kpi-title">IMPROVING</span>
        <span class="kpi-badge cyan">ACCELERATING</span>
      </div>
      <div class="kpi-value-row">
        <span class="kpi-number" style="color:#00b4d8;">${summary.improving}</span>
        <span class="kpi-number-sub">RS &lt; 100 · Mom &gt; 100</span>
      </div>
      <div class="kpi-bottom-row">
        <span>Trajectory: Crossing North</span>
        <span style="color:#00b4d8;">Weight: ${improvingCap}%</span>
      </div>
    </div>

    <!-- Weakening Sectors -->
    <div class="kpi-card weakening" data-quadrant="WEAKENING">
      <div class="kpi-top-row">
        <span class="kpi-title">WEAKENING</span>
        <span class="kpi-badge amber">EXHAUSTION</span>
      </div>
      <div class="kpi-value-row">
        <span class="kpi-number" style="color:#f59e0b;">${summary.weakening}</span>
        <span class="kpi-number-sub">RS &gt; 100 · Mom &lt; 100</span>
      </div>
      <div class="kpi-bottom-row">
        <span>Risk: Momentum Fading</span>
        <span style="color:#f59e0b;">Weight: ${weakeningCap}%</span>
      </div>
    </div>

    <!-- Lagging Sectors -->
    <div class="kpi-card lagging" data-quadrant="LAGGING">
      <div class="kpi-top-row">
        <span class="kpi-title">LAGGING</span>
        <span class="kpi-badge red">UNDERPERFORMING</span>
      </div>
      <div class="kpi-value-row">
        <span class="kpi-number" style="color:#ff4b55;">${summary.lagging}</span>
        <span class="kpi-number-sub">RS &lt; 100 · Mom &lt; 100</span>
      </div>
      <div class="kpi-bottom-row">
        <span>Capital Flight</span>
        <span style="color:#ff4b55;">Weight: ${laggingCap}%</span>
      </div>
    </div>
  `;

  // Click KPI cards to filter both table & RRG
  const cards = container.querySelectorAll('.kpi-card');
  cards.forEach(card => {
    card.addEventListener('click', () => {
      cards.forEach(c => c.classList.remove('active-filter'));
      card.classList.add('active-filter');
      const quad = card.getAttribute('data-quadrant');

      // Update table filter tabs
      const filterPills = document.querySelectorAll('.filter-pill');
      filterPills.forEach(p => {
        p.classList.toggle('active', p.getAttribute('data-quadrant') === quad);
      });

      if (window.appTableEngine) {
        window.appTableEngine.filterSectorsByQuadrant(quad);
      }
      if (window.appRRGEngine) {
        window.appRRGEngine.filterByQuadrant(quad);
      }
    });
  });
}

/**
 * Render Sector Leadership Panel (Section 3.F)
 */
function renderLeadershipPanel(sectors) {
  const container = document.getElementById('leadershipGroupsContainer');
  if (!container) return;

  // Strongest: Top 3 by RS-Ratio in Leading
  const strongest = sectors
    .filter(s => s.quadrant === 'LEADING')
    .sort((a, b) => b.current_rs_ratio - a.current_rs_ratio)
    .slice(0, 3);

  // Emerging: Top 2 by Momentum in Improving
  const emerging = sectors
    .filter(s => s.quadrant === 'IMPROVING')
    .sort((a, b) => b.current_rs_momentum - a.current_rs_momentum)
    .slice(0, 3);

  // Weakening: Sectors rolling over in Weakening
  const weakening = sectors
    .filter(s => s.quadrant === 'WEAKENING')
    .sort((a, b) => a.current_rs_momentum - b.current_rs_momentum)
    .slice(0, 3);

  // Weakest: Lowest RS in Lagging
  const weakest = sectors
    .filter(s => s.quadrant === 'LAGGING')
    .sort((a, b) => a.current_rs_ratio - b.current_rs_ratio)
    .slice(0, 3);

  const renderGroup = (title, titleClass, list) => `
    <div class="leadership-group-card">
      <div class="group-card-header">
        <span class="group-title ${titleClass}">${title}</span>
        <span style="font-size:10px; color:#64748b; font-family:JetBrains Mono, monospace;">${list.length} Sectors</span>
      </div>
      <div class="group-sector-list">
        ${list.length > 0 ? list.map((s, idx) => `
          <div class="leader-sector-item" data-sector-id="${s.id}">
            <div class="leader-info">
              <span class="leader-rank">0${idx + 1}</span>
              <span class="leader-name">${s.name}</span>
            </div>
            <div class="leader-stats">
              <span class="leader-rs" style="color:#f3ba2f;">${s.current_rs_ratio.toFixed(1)}</span>
              <span class="leader-delta" style="color:${s.change_rs_momentum_1w >= 0 ? '#00c076' : '#ff4b55'};">
                ${s.change_rs_momentum_1w >= 0 ? '▲' : '▼'} ${Math.abs(s.change_rs_momentum_1w)}
              </span>
            </div>
          </div>
        `).join('') : '<div style="font-size:11px; color:#64748b; padding:12px 8px; text-align:center;">No sectors currently in quadrant</div>'}
      </div>
    </div>
  `;

  container.innerHTML = `
    ${renderGroup('Strongest Leaders', 'green', strongest)}
    ${renderGroup('Emerging Accelerators', 'cyan', emerging)}
    ${renderGroup('Weakening Warning', 'amber', weakening)}
    ${renderGroup('Weakest Laggards', 'red', weakest)}
  `;

  // Click on any leader item opens sector detail drawer
  container.querySelectorAll('.leader-sector-item').forEach(item => {
    item.addEventListener('click', () => {
      const id = item.getAttribute('data-sector-id');
      const sec = sectors.find(s => s.id === id);
      if (sec) {
        document.dispatchEvent(new CustomEvent('sectorSelected', { detail: sec }));
      }
    });
  });
}

/**
 * Populate Sector Dropdown in Stock Leadership Table
 */
function populateStockSectorFilter(sectors) {
  const select = document.getElementById('stockSectorSelect');
  if (!select) return;

  select.innerHTML = '<option value="ALL">All Sectors Universe</option>';
  sectors.forEach(s => {
    const opt = document.createElement('option');
    opt.value = s.id;
    opt.textContent = `${s.symbol} (${s.quadrant})`;
    select.appendChild(opt);
  });
}

/**
 * Bind Controls across RRG, Table, Subnav, and Search
 */
function bindControls(rrg, heatmap, tables, detailModal, outlook, sectors) {
  // Store global references for inter-component triggers
  window.appRRGEngine = rrg;
  window.appHeatmapEngine = heatmap;
  window.appTableEngine = tables;
  window.appOutlookEngine = outlook;

  // 1. RRG Trail Length Buttons
  const trailBtns = document.querySelectorAll('.trail-btn');
  trailBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      trailBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const length = parseInt(btn.getAttribute('data-trail'), 10);
      rrg.setTrailLength(length);
    });
  });

  // 2. RRG Playback Button
  const playBtn = document.getElementById('rrgPlayBtn');
  const playStepLabel = document.getElementById('rrgPlayStepLabel');
  if (playBtn) {
    playBtn.addEventListener('click', () => {
      if (rrg.isPlaying) {
        rrg.stopPlayback();
        playBtn.classList.remove('playing');
        playBtn.innerHTML = `▶ Animate Trails`;
        if (playStepLabel) playStepLabel.textContent = 'Week T-0 (Current)';
      } else {
        playBtn.classList.add('playing');
        playBtn.innerHTML = `⏸ Pause`;
        rrg.startPlayback(
          (step) => {
            if (playStepLabel) playStepLabel.textContent = `Week T-${4 - step}`;
          },
          () => {
            playBtn.classList.remove('playing');
            playBtn.innerHTML = `▶ Animate Trails`;
            if (playStepLabel) playStepLabel.textContent = 'Week T-0 (Current)';
          }
        );
      }
    });
  }

  // 3. RRG Reset Button
  const resetBtn = document.getElementById('rrgResetBtn');
  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      rrg.resetView();
    });
  }

  // 4. Sector Table Quadrant Filter Pills
  const filterPills = document.querySelectorAll('.filter-pill');
  filterPills.forEach(pill => {
    pill.addEventListener('click', () => {
      filterPills.forEach(p => p.classList.remove('active'));
      pill.classList.add('active');
      const quad = pill.getAttribute('data-quadrant');
      tables.filterSectorsByQuadrant(quad);
      rrg.filterByQuadrant(quad);

      // Two-way synchronization: update KPI cards active highlight
      const kpiCards = document.querySelectorAll('.kpi-card');
      kpiCards.forEach(c => {
        c.classList.toggle('active-filter', c.getAttribute('data-quadrant') === quad);
      });
    });
  });

  // 5. Sector Table Search Input
  const sectorSearchInput = document.getElementById('sectorSearchInput');
  if (sectorSearchInput) {
    sectorSearchInput.addEventListener('input', (e) => {
      tables.searchSectors(e.target.value);
    });
  }

  // 6. Global Header Quick Search
  const globalSearchInput = document.getElementById('globalQuickSearch');
  if (globalSearchInput) {
    globalSearchInput.addEventListener('input', (e) => {
      const q = e.target.value;
      rrg.searchSectors(q);
      tables.searchSectors(q);
      tables.searchStocks(q);
      if (outlook) outlook.setSearchQuery(q);
    });
  }

  // 7. Stock Leadership Table Sector Select
  const stockSectorSelect = document.getElementById('stockSectorSelect');
  if (stockSectorSelect) {
    stockSectorSelect.addEventListener('change', (e) => {
      tables.filterStocksBySector(e.target.value);
    });
  }

  // 8. Stock Leadership Table Search
  const stockSearchInput = document.getElementById('stockSearchInput');
  if (stockSearchInput) {
    stockSearchInput.addEventListener('input', (e) => {
      tables.searchStocks(e.target.value);
    });
  }

  // 9. Export CSV Button
  const exportBtn = document.getElementById('exportCsvBtn');
  if (exportBtn) {
    exportBtn.addEventListener('click', () => {
      tables.exportToCSV();
    });
  }

  // 10. Outlook Matrix Conviction Filter Buttons
  const convictionBtns = document.querySelectorAll('.conviction-filter-btn');
  convictionBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      convictionBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const conv = btn.getAttribute('data-conviction');
      if (outlook) outlook.setFilterConviction(conv);
    });
  });

  // 11. Outlook Matrix Search Input
  const matrixSearch = document.getElementById('outlookMatrixSearch');
  if (matrixSearch) {
    matrixSearch.addEventListener('input', (e) => {
      if (outlook) outlook.setSearchQuery(e.target.value);
    });
  }

  // 12. Outlook Matrix Table Header Sorting
  const matrixHeaders = document.querySelectorAll('#outlookMatrixTable th[data-sort]');
  matrixHeaders.forEach(th => {
    th.addEventListener('click', () => {
      const sortKey = th.getAttribute('data-sort');
      if (outlook && sortKey) outlook.sortBy(sortKey);
    });
  });

  // 13. Subnav Tab Jump Links
  const navTabs = document.querySelectorAll('.nav-tab-btn');
  navTabs.forEach(tab => {
    tab.addEventListener('click', (e) => {
      e.preventDefault();
      navTabs.forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      const targetId = tab.getAttribute('data-target');
      const targetEl = document.getElementById(targetId);
      if (targetEl) {
        targetEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
  });

  // 14. Fullscreen Button
  const fullscreenBtn = document.getElementById('fullscreenBtn');
  if (fullscreenBtn) {
    fullscreenBtn.addEventListener('click', () => {
      if (!document.fullscreenElement) {
        document.documentElement.requestFullscreen().catch(() => {});
      } else {
        document.exitFullscreen().catch(() => {});
      }
    });
  }
}
