/**
 * MITS 360° - RELATIVE ROTATION GRAPH (RRG) VISUALIZATION ENGINE
 * High-performance Canvas-based institutional rotation graph
 * Benchmark Origin: (100.00, 100.00)
 */

class RRGEngine {
  constructor(canvasId, containerId, tooltipId) {
    this.canvas = document.getElementById(canvasId);
    this.ctx = this.canvas.getContext('2d');
    this.container = document.getElementById(containerId);
    this.tooltip = document.getElementById(tooltipId);

    this.sectors = [];
    this.filteredSectors = [];
    this.selectedSectorId = null;
    this.hoveredSectorId = null;

    // Viewport & Scale settings
    this.centerRS = 100.0;
    this.centerMom = 100.0;
    this.minRange = 5.5; // +- 5.5 from center (94.5 to 105.5)
    this.trailLength = 5; // number of historical nodes (up to 5)

    // Animation / Playback state
    this.isPlaying = false;
    this.playbackStep = 4; // 0 to 4 (T-4 to T-0)
    this.playbackTimer = null;

    // Quadrant theme colors
    this.colors = {
      leading: '#00c076',
      improving: '#00b4d8',
      weakening: '#f59e0b',
      lagging: '#ff4b55',
      grid: '#1e293b',
      gridOrigin: '#334155',
      textDim: '#64748b',
      gold: '#d4af37'
    };

    this.initEvents();
    this.resize();
  }

  initEvents() {
    window.addEventListener('resize', () => {
      this.resize();
      this.render();
    });

    this.canvas.addEventListener('mousemove', (e) => this.handleMouseMove(e));
    this.canvas.addEventListener('mouseleave', () => this.handleMouseLeave());
    this.canvas.addEventListener('click', (e) => this.handleClick(e));
  }

  resize() {
    const rect = this.container.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.width = rect.width;
    this.height = rect.height;

    this.canvas.width = this.width * dpr;
    this.canvas.height = this.height * dpr;
    this.ctx.scale(dpr, dpr);
  }

  setData(sectors) {
    this.sectors = sectors;
    this.filteredSectors = [...sectors];
    this.calculateDynamicBounds();
    this.render();
  }

  calculateDynamicBounds() {
    let maxDelta = this.minRange;
    this.sectors.forEach(s => {
      s.historical_trail.forEach(pt => {
        const dRS = Math.abs(pt.rs_ratio - 100);
        const dMom = Math.abs(pt.rs_momentum - 100);
        if (dRS > maxDelta) maxDelta = dRS;
        if (dMom > maxDelta) maxDelta = dMom;
      });
    });
    this.currentRange = Math.ceil(maxDelta * 1.15 * 10) / 10;
  }

  setTrailLength(length) {
    this.trailLength = Math.max(1, Math.min(5, length));
    this.render();
  }

  filterByQuadrant(quadrant) {
    if (!quadrant || quadrant === 'ALL') {
      this.filteredSectors = [...this.sectors];
    } else {
      this.filteredSectors = this.sectors.filter(s => s.quadrant.toUpperCase() === quadrant.toUpperCase());
    }
    this.render();
  }

  searchSectors(query) {
    if (!query) {
      this.filteredSectors = [...this.sectors];
    } else {
      const q = query.toLowerCase().trim();
      this.filteredSectors = this.sectors.filter(s =>
        s.id.toLowerCase().includes(q) ||
        s.symbol.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q)
      );
    }
    this.render();
  }

  toCanvasCoords(rs, mom) {
    const originX = this.width / 2;
    const originY = this.height / 2;

    const scaleX = (this.width * 0.44) / this.currentRange;
    const scaleY = (this.height * 0.44) / this.currentRange;

    const x = originX + (rs - 100) * scaleX;
    const y = originY - (mom - 100) * scaleY; // Invert Y because canvas Y grows downwards
    return { x, y };
  }

  fromCanvasCoords(x, y) {
    const originX = this.width / 2;
    const originY = this.height / 2;
    const scaleX = (this.width * 0.44) / this.currentRange;
    const scaleY = (this.height * 0.44) / this.currentRange;

    const rs = 100 + (x - originX) / scaleX;
    const mom = 100 - (y - originY) / scaleY;
    return { rs, mom };
  }

  getQuadrantColor(quadrant) {
    switch (quadrant) {
      case 'LEADING': return this.colors.leading;
      case 'IMPROVING': return this.colors.improving;
      case 'WEAKENING': return this.colors.weakening;
      case 'LAGGING': return this.colors.lagging;
      default: return this.colors.gold;
    }
  }

  render() {
    this.ctx.clearRect(0, 0, this.width, this.height);

    this.drawBackgroundGrid();
    this.drawCenterAxes();
    this.drawTrailsAndNodes();
  }

  drawBackgroundGrid() {
    const originX = this.width / 2;
    const originY = this.height / 2;

    this.ctx.save();
    this.ctx.strokeStyle = this.colors.grid;
    this.ctx.lineWidth = 1;
    this.ctx.setLineDash([3, 4]);

    // Concentric reference rings from origin (100, 100)
    const scaleX = (this.width * 0.44) / this.currentRange;
    [2, 4, 6].forEach(delta => {
      const radius = delta * scaleX;
      this.ctx.beginPath();
      this.ctx.arc(originX, originY, radius, 0, Math.PI * 2);
      this.ctx.stroke();

      // Ring watermark labels
      this.ctx.fillStyle = '#1e293b';
      this.ctx.font = '9px JetBrains Mono, monospace';
      this.ctx.fillText(`Δ ±${delta}`, originX + radius + 4, originY - 4);
    });

    // Rectangular grid intervals
    const step = 2.0;
    const numSteps = Math.ceil(this.currentRange / step);

    for (let i = -numSteps; i <= numSteps; i++) {
      if (i === 0) continue;
      const rsVal = 100 + i * step;
      const { x } = this.toCanvasCoords(rsVal, 100);

      this.ctx.beginPath();
      this.ctx.moveTo(x, 0);
      this.ctx.lineTo(x, this.height);
      this.ctx.stroke();

      // X-Axis Tick Labels
      this.ctx.fillStyle = this.colors.textDim;
      this.ctx.font = '10px JetBrains Mono, monospace';
      this.ctx.textAlign = 'center';
      this.ctx.fillText(rsVal.toFixed(1), x, this.height - 18);

      const momVal = 100 + i * step;
      const { y } = this.toCanvasCoords(100, momVal);

      this.ctx.beginPath();
      this.ctx.moveTo(0, y);
      this.ctx.lineTo(this.width, y);
      this.ctx.stroke();

      // Y-Axis Tick Labels
      this.ctx.textAlign = 'left';
      this.ctx.fillText(momVal.toFixed(1), 24, y - 4);
    }

    this.ctx.restore();
  }

  drawCenterAxes() {
    const originX = this.width / 2;
    const originY = this.height / 2;

    this.ctx.save();

    // Solid Benchmark Axis lines at 100.00
    this.ctx.strokeStyle = this.colors.gridOrigin;
    this.ctx.lineWidth = 1.5;
    this.ctx.beginPath();
    this.ctx.moveTo(0, originY);
    this.ctx.lineTo(this.width, originY);
    this.ctx.moveTo(originX, 0);
    this.ctx.lineTo(originX, this.height);
    this.ctx.stroke();

    // Center Origin Mark
    this.ctx.fillStyle = this.colors.gold;
    this.ctx.beginPath();
    this.ctx.arc(originX, originY, 4, 0, Math.PI * 2);
    this.ctx.fill();

    // Benchmark Origin Label
    this.ctx.font = 'bold 10px JetBrains Mono, monospace';
    this.ctx.fillStyle = this.colors.gold;
    this.ctx.textAlign = 'right';
    this.ctx.fillText('BENCHMARK 100.0', originX - 10, originY - 10);

    this.ctx.restore();
  }

  drawTrailsAndNodes() {
    const currentStepIndex = this.isPlaying ? this.playbackStep : 4;

    this.filteredSectors.forEach(sector => {
      const isHovered = sector.id === this.hoveredSectorId;
      const isSelected = sector.id === this.selectedSectorId;
      const quadColor = this.getQuadrantColor(sector.quadrant);

      const trail = sector.historical_trail.slice(0, currentStepIndex + 1);
      const points = trail.map(t => this.toCanvasCoords(t.rs_ratio, t.rs_momentum));

      if (points.length < 1) return;

      // 1. Draw Rotation Trail Line with Arrowheads
      if (this.trailLength > 1 && points.length > 1) {
        const startIdx = Math.max(0, points.length - this.trailLength);
        const visiblePoints = points.slice(startIdx);

        for (let i = 0; i < visiblePoints.length - 1; i++) {
          const p1 = visiblePoints[i];
          const p2 = visiblePoints[i + 1];

          const progress = (i + 1) / (visiblePoints.length);
          const alpha = 0.2 + progress * 0.7;

          this.ctx.save();
          this.ctx.strokeStyle = quadColor;
          this.ctx.globalAlpha = isHovered ? 1.0 : (isSelected ? 0.9 : alpha);
          this.ctx.lineWidth = isHovered ? 2.5 : 1.5;

          this.ctx.beginPath();
          this.ctx.moveTo(p1.x, p1.y);
          this.ctx.lineTo(p2.x, p2.y);
          this.ctx.stroke();

          // Intermediate small trail nodes
          this.ctx.fillStyle = quadColor;
          this.ctx.beginPath();
          this.ctx.arc(p1.x, p1.y, 2.5, 0, Math.PI * 2);
          this.ctx.fill();

          // Arrowhead pointing forward on the latest segment
          if (i === visiblePoints.length - 2) {
            this.drawArrowhead(p1.x, p1.y, p2.x, p2.y, quadColor);
          }

          this.ctx.restore();
        }
      }

      // 2. Draw Active/Current Head Node
      const headPoint = points[points.length - 1];
      const headData = trail[trail.length - 1];

      this.ctx.save();

      // Glow effect for hovered or selected sector
      if (isHovered || isSelected) {
        this.ctx.shadowColor = quadColor;
        this.ctx.shadowBlur = 14;
      }

      // Node Circle
      this.ctx.fillStyle = quadColor;
      this.ctx.beginPath();
      this.ctx.arc(headPoint.x, headPoint.y, isHovered ? 7 : 5.5, 0, Math.PI * 2);
      this.ctx.fill();

      // Outer Ring
      this.ctx.strokeStyle = '#080c14';
      this.ctx.lineWidth = 1.5;
      this.ctx.stroke();

      // Sector Code Label Pill
      const labelText = sector.id;
      this.ctx.font = 'bold 10px JetBrains Mono, monospace';
      const textMetrics = this.ctx.measureText(labelText);
      const textWidth = textMetrics.width;
      const pillWidth = textWidth + 10;
      const pillHeight = 16;
      const pillX = headPoint.x + 8;
      const pillY = headPoint.y - pillHeight / 2;

      // Label background pill
      this.ctx.fillStyle = isHovered ? '#1a253c' : 'rgba(12, 17, 28, 0.88)';
      this.ctx.strokeStyle = isHovered ? quadColor : 'rgba(51, 65, 85, 0.8)';
      this.ctx.lineWidth = 1;

      this.roundRect(pillX, pillY, pillWidth, pillHeight, 3);
      this.ctx.fill();
      this.ctx.stroke();

      // Label Text
      this.ctx.fillStyle = isHovered ? '#ffffff' : '#e2e8f0';
      this.ctx.textAlign = 'center';
      this.ctx.textBaseline = 'middle';
      this.ctx.fillText(labelText, pillX + pillWidth / 2, pillY + pillHeight / 2 + 0.5);

      this.ctx.restore();
    });
  }

  drawArrowhead(fromX, fromY, toX, toY, color) {
    const headlen = 7;
    const angle = Math.atan2(toY - fromY, toX - fromX);

    this.ctx.save();
    this.ctx.fillStyle = color;
    this.ctx.beginPath();
    this.ctx.moveTo(toX, toY);
    this.ctx.lineTo(
      toX - headlen * Math.cos(angle - Math.PI / 6),
      toY - headlen * Math.sin(angle - Math.PI / 6)
    );
    this.ctx.lineTo(
      toX - headlen * Math.cos(angle + Math.PI / 6),
      toY - headlen * Math.sin(angle + Math.PI / 6)
    );
    this.ctx.closePath();
    this.ctx.fill();
    this.ctx.restore();
  }

  roundRect(x, y, w, h, r) {
    if (w < 2 * r) r = w / 2;
    if (h < 2 * r) r = h / 2;
    this.ctx.beginPath();
    this.ctx.moveTo(x + r, y);
    this.ctx.arcTo(x + w, y, x + w, y + h, r);
    this.ctx.arcTo(x + w, y + h, x, y + h, r);
    this.ctx.arcTo(x, y + h, x, y, r);
    this.ctx.arcTo(x, y, x + w, y, r);
    this.ctx.closePath();
  }

  handleMouseMove(e) {
    const rect = this.canvas.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    let foundSector = null;
    const currentStepIndex = this.isPlaying ? this.playbackStep : 4;

    for (let sector of this.filteredSectors) {
      const trail = sector.historical_trail.slice(0, currentStepIndex + 1);
      const head = trail[trail.length - 1];
      const pt = this.toCanvasCoords(head.rs_ratio, head.rs_momentum);

      // Hit radius: 18px around node
      const dist = Math.hypot(mouseX - pt.x, mouseY - pt.y);
      if (dist < 20) {
        foundSector = sector;
        break;
      }
    }

    if (foundSector) {
      this.hoveredSectorId = foundSector.id;
      this.canvas.style.cursor = 'pointer';
      this.showTooltip(foundSector, e.clientX, e.clientY);
    } else {
      this.hoveredSectorId = null;
      this.canvas.style.cursor = 'crosshair';
      this.hideTooltip();
    }

    this.render();
  }

  handleMouseLeave() {
    this.hoveredSectorId = null;
    this.hideTooltip();
    this.render();
  }

  handleClick(e) {
    if (this.hoveredSectorId) {
      this.selectedSectorId = this.hoveredSectorId;
      const sector = this.sectors.find(s => s.id === this.hoveredSectorId);
      if (sector) {
        document.dispatchEvent(new CustomEvent('sectorSelected', { detail: sector }));
      }
    }
  }

  showTooltip(sector, clientX, clientY) {
    if (!this.tooltip) return;

    const quadClass = sector.quadrant.toLowerCase();
    const rsDelta = sector.change_rs_ratio_1w >= 0 ? `+${sector.change_rs_ratio_1w}` : sector.change_rs_ratio_1w;
    const momDelta = sector.change_rs_momentum_1w >= 0 ? `+${sector.change_rs_momentum_1w}` : sector.change_rs_momentum_1w;

    this.tooltip.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
        <span style="font-weight:800; font-size:13px; color:#fff;">${sector.name}</span>
        <span class="badge-quadrant ${quadClass}">${sector.quadrant}</span>
      </div>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; font-family:JetBrains Mono, monospace; margin-bottom:6px;">
        <div>
          <span style="color:#64748b; font-size:10px;">RS-RATIO</span><br/>
          <strong style="color:#f3ba2f; font-size:13px;">${sector.current_rs_ratio.toFixed(2)}</strong>
          <span style="font-size:10px; color:${sector.change_rs_ratio_1w >= 0 ? '#00c076' : '#ff4b55'};">(${rsDelta})</span>
        </div>
        <div>
          <span style="color:#64748b; font-size:10px;">RS-MOMENTUM</span><br/>
          <strong style="color:#38bdf8; font-size:13px;">${sector.current_rs_momentum.toFixed(2)}</strong>
          <span style="font-size:10px; color:${sector.change_rs_momentum_1w >= 0 ? '#00c076' : '#ff4b55'};">(${momDelta})</span>
        </div>
      </div>
      <div style="border-top:1px solid #202b3f; padding-top:6px; font-size:11px; display:flex; justify-content:space-between; color:#94a3b8;">
        <span>Breadth &gt; 50DMA: <strong style="color:#fff;">${sector.breadth.pct_above_50dma}%</strong></span>
        <span>Cap Weight: <strong style="color:#fff;">${sector.market_cap_weight_pct}%</strong></span>
      </div>
      <div style="font-size:10px; color:#d4af37; margin-top:4px; text-align:right;">Click to inspect details →</div>
    `;

    const offsetX = 16;
    const offsetY = 16;

    // Boundary check so tooltip does not overflow right/bottom
    const tooltipWidth = 260;
    const tooltipHeight = 130;
    let left = clientX + offsetX;
    let top = clientY + offsetY;

    if (left + tooltipWidth > window.innerWidth) {
      left = clientX - tooltipWidth - offsetX;
    }
    if (top + tooltipHeight > window.innerHeight) {
      top = clientY - tooltipHeight - offsetY;
    }

    this.tooltip.style.left = `${left}px`;
    this.tooltip.style.top = `${top}px`;
    this.tooltip.classList.add('active');
  }

  hideTooltip() {
    if (this.tooltip) {
      this.tooltip.classList.remove('active');
    }
  }

  startPlayback(onStepChange, onComplete) {
    if (this.isPlaying) return;
    this.isPlaying = true;
    this.playbackStep = 0;

    this.playbackTimer = setInterval(() => {
      this.playbackStep++;
      if (onStepChange) onStepChange(this.playbackStep);
      this.render();

      if (this.playbackStep >= 4) {
        this.stopPlayback();
        if (onComplete) onComplete();
      }
    }, 700);
  }

  stopPlayback() {
    this.isPlaying = false;
    clearInterval(this.playbackTimer);
    this.playbackStep = 4;
    this.render();
  }

  resetView() {
    this.calculateDynamicBounds();
    this.selectedSectorId = null;
    this.hoveredSectorId = null;
    this.render();
  }
}

// Global export for app.js
window.RRGEngine = RRGEngine;
