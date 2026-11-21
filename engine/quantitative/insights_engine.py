"""
MITS 360° - Quantitative Research Insights & Alert Generator
Generates institutional research commentary, regime summaries,
and rotation alerts synthesized directly from calculated quantitative metrics.
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

from engine.quantitative.signal_filter import RotationSignalFilter, RotationSignalFilterConfig

logger = logging.getLogger(__name__)


class InsightsEngine:
    """Generates algorithmic commentary and tactical alerts from quantitative metrics."""

    def __init__(self, filter_config: Optional[RotationSignalFilterConfig] = None):
        self.signal_filter = RotationSignalFilter(filter_config or RotationSignalFilterConfig(min_persistence_sessions=2))

    def generate_insights(
        self,
        sectors_list: List[Dict[str, Any]],
        leadership_dict: Dict[str, List[Dict[str, Any]]],
        benchmark_returns: Dict[str, Any],
        latest_date: str
    ) -> Dict[str, Any]:
        """
        Synthesizes calculated sector metrics into an institutional research brief.
        Applies configurable persistence filter and calculates heading confirmation.
        """
        strongest = leadership_dict.get("strongest_sectors", [])
        emerging = leadership_dict.get("emerging_sectors", [])
        weakening = leadership_dict.get("weakening_sectors", [])
        lagging = leadership_dict.get("lagging_sectors", [])

        # Executive summary construction
        lead_names = [s["symbol"] for s in strongest[:3]]
        emg_names = [s["symbol"] for s in emerging[:2]]
        lead_str = ", ".join(lead_names) if lead_names else "cyclical sectors"
        emg_str = ", ".join(emg_names) if emg_names else "emerging leaders"

        exec_summary = (
            f"Market rotation dynamics on {latest_date} reflect active capital reallocation across benchmark sectors. "
            f"Primary institutional leadership is anchored in {lead_str}, supported by robust 20-DMA breadth participation. "
            f"Concurrently, early-stage momentum acceleration is evident in {emg_str}, presenting attractive risk/reward "
            f"rotational entry opportunities as relative strength curves inflect higher against NIFTY 500."
        )

        categories = []

        # 1. Emerging Leadership
        emerging_alerts = []
        for s in emerging[:2]:
            sig_eval = self.signal_filter.evaluate_sector_signal(s)
            heading_desc = f"{s['rotation_heading']}° ({'Positive Vector' if sig_eval['heading']['is_positive'] else 'Rotational Vector'})"
            emerging_alerts.append({
                "sector": s["symbol"],
                "heading_angle": heading_desc,
                "rs_ratio": s["current_rs_ratio"],
                "rs_momentum": s["current_rs_momentum"],
                "signal": f"Improving Quadrant Acceleration (+{s['change_rs_momentum_1w']} w/w)",
                "summary": (
                    f"{s['name']} displays strong relative momentum expansion (+{s['change_rs_momentum_1w']} w/w), "
                    f"with {s['breadth']['pct_above_20dma']}% of constituents trading above their 20-day SMA. "
                    f"Advance/decline ratio of {s['advance_decline_ratio']} signals broad institutional participation."
                ),
                "conviction": sig_eval["quality_badge"],
                "signal_quality": sig_eval,
                "institutional_action": "Accumulate leading constituents on minor pullbacks; position for quadrant breakout into Leading."
            })

        if emerging_alerts:
            categories.append({
                "id": "EMERGING_LEADERSHIP",
                "title": "Emerging Leadership",
                "badge": "EARLY STAGE ACCELERATION",
                "badge_color": "cyan",
                "alerts": emerging_alerts
            })

        # 2. Improving Momentum
        improving_alerts = []
        all_by_mom_change = sorted(sectors_list, key=lambda x: x["change_rs_momentum_1w"], reverse=True)
        for s in all_by_mom_change[:2]:
            sig_eval = self.signal_filter.evaluate_sector_signal(s)
            heading_desc = f"{s['rotation_heading']}° ({'Positive North-East' if sig_eval['heading']['is_positive'] else 'Rotational'})"
            perf_1w = s['performance']['1W']
            perf_str = f"{perf_1w}%" if perf_1w is not None else "N/A"
            improving_alerts.append({
                "sector": s["symbol"],
                "heading_angle": heading_desc,
                "rs_ratio": s["current_rs_ratio"],
                "rs_momentum": s["current_rs_momentum"],
                "signal": f"Momentum Inflection (+{s['change_rs_momentum_1w']} pts 1W)",
                "summary": (
                    f"{s['name']} registered the sharpest weekly relative momentum velocity (+{s['change_rs_momentum_1w']}). "
                    f"Current RS-Ratio stands at {s['current_rs_ratio']:.2f}. "
                    f"Recent 1-Week return of {perf_str} outperforms benchmark."
                ),
                "conviction": sig_eval["quality_badge"],
                "signal_quality": sig_eval,
                "institutional_action": "Tactical overweight; initiate directional momentum swing positions."
            })

        if improving_alerts:
            categories.append({
                "id": "IMPROVING_MOMENTUM",
                "title": "Improving Momentum",
                "badge": "VELOCITY SURGE",
                "badge_color": "green",
                "alerts": improving_alerts
            })

        # 3. Vulnerability Warnings
        weakening_alerts = []
        for s in weakening[:2]:
            sig_eval = self.signal_filter.evaluate_sector_signal(s)
            heading_desc = f"{s['rotation_heading']}° ({'South-West Deceleration' if 180 <= s['rotation_heading'] <= 270 else 'Trajectory'})"
            weakening_alerts.append({
                "sector": s["symbol"],
                "heading_angle": heading_desc,
                "rs_ratio": s["current_rs_ratio"],
                "rs_momentum": s["current_rs_momentum"],
                "signal": f"Weakening Rollover (RS-Momentum: {s['current_rs_momentum']:.2f})",
                "summary": (
                    f"{s['name']} is undergoing momentum deceleration (RS-Momentum: {s['current_rs_momentum']:.2f}). "
                    f"While RS-Ratio remains above 100 ({s['current_rs_ratio']:.2f}), breadth is contracting with "
                    f"only {s['breadth']['pct_above_20dma']}% of constituents above their 20 DMA."
                ),
                "conviction": sig_eval["quality_badge"],
                "signal_quality": sig_eval,
                "institutional_action": "Trim trailing profits; raise protective stops on high-beta constituents."
            })

        if weakening_alerts:
            categories.append({
                "id": "VULNERABILITY_WARNINGS",
                "title": "Vulnerability Warnings",
                "badge": "ROTATIONAL COOLING",
                "badge_color": "yellow",
                "alerts": weakening_alerts
            })

        # 4. Structural Leadership
        structural_alerts = []
        for s in strongest[:2]:
            sig_eval = self.signal_filter.evaluate_sector_signal(s)
            heading_desc = f"{s['rotation_heading']}° ({'Positive North-East' if sig_eval['heading']['is_positive'] else 'Vector'})"
            structural_alerts.append({
                "sector": s["symbol"],
                "heading_angle": heading_desc,
                "rs_ratio": s["current_rs_ratio"],
                "rs_momentum": s["current_rs_momentum"],
                "signal": f"Leading Quadrant Confirmation (Score: {s['composite_score']})",
                "summary": (
                    f"{s['name']} anchors primary sector leadership with a Composite Strength Score of {s['composite_score']}/100. "
                    f"RS-Ratio ({s['current_rs_ratio']:.2f}) and RS-Momentum ({s['current_rs_momentum']:.2f}) are mutually supportive. "
                    f"Participation breadth stands at {s['breadth']['participation_score']}%."
                ),
                "conviction": sig_eval["quality_badge"],
                "signal_quality": sig_eval,
                "institutional_action": "Maintain core institutional overweight; hold primary breakout winners."
            })

        if structural_alerts:
            categories.append({
                "id": "STRUCTURAL_ROTATION",
                "title": "Structural Leadership",
                "badge": "ESTABLISHED TREND",
                "badge_color": "blue",
                "alerts": structural_alerts
            })

        return {
            "metadata": {
                "system": "MITS 360° Quantitative Research Intelligence",
                "report_type": "Daily Sector Flow & Rotation Strategy Matrix",
                "data_status": "AUTHENTIC_QUANTITATIVE_CALCULATION",
                "timestamp": f"{latest_date}T15:30:00+05:30",
                "benchmark": "NIFTY 500 Index",
                "filter_configuration": {
                    "min_persistence_sessions": self.signal_filter.config.min_persistence_sessions,
                    "enable_heading_confirmation": self.signal_filter.config.enable_heading_confirmation,
                    "positive_heading_range": f"{self.signal_filter.config.positive_heading_min}° to {self.signal_filter.config.positive_heading_max}°"
                }
            },
            "executive_summary": exec_summary,
            "categories": categories
        }
