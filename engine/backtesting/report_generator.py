"""
MITS 360° - Quantitative Backtesting Report Generator (Task 4 & 5)
Formats point-in-time backtest results into standardized JSON outputs
and institutional Markdown performance reports.
"""

import json
import logging
from typing import Dict, Any
from pathlib import Path
from engine.config import METADATA_DIR

logger = logging.getLogger(__name__)


class BacktestReportGenerator:
    """Generates structured JSON datasets and readable performance reports."""

    def __init__(self):
        pass

    def save_report_json(self, results: Dict[str, Any], filename: str = "backtest_report.json") -> Path:
        """Saves backtest results dictionary to data/metadata/backtest_report.json."""
        out_path = METADATA_DIR / filename
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        logger.info(f"Backtest report JSON written to {out_path}.")
        return out_path

    def generate_markdown_summary(self, results: Dict[str, Any]) -> str:
        """Constructs an institutional Markdown summary table from backtest results."""
        meta = results["metadata"]
        quads = results["quadrant_performance"]
        trans = results["transition_performance"]
        pers = results["signal_persistence"]
        whip = results["whipsaw_metrics"]
        tiers = results["composite_score_quintiles"]

        lines = []
        lines.append("# MITS 360° – HISTORICAL ROTATION BACKTEST REPORT")
        lines.append(f"**Benchmark:** {meta['benchmark']} | **Period:** {meta['start_date']} to {meta['end_date']} ({meta['total_sessions_analyzed']} sessions)")
        lines.append(f"**Total Observations:** {meta['total_observations']} | **Sectors Tracked:** {meta['sectors_tracked']}")
        lines.append("")

        # Section 1: Quadrant-Wise Forward Performance
        lines.append("## 1. QUADRANT-WISE FORWARD PERFORMANCE & ALPHA")
        lines.append("| Quadrant | Samples | 5D Return | 5D Alpha | 5D Win % | 20D Return | 20D Alpha | 20D Win % | 60D Alpha | 20D Info Ratio |")
        lines.append("|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|")

        for q_name in ["LEADING", "IMPROVING", "WEAKENING", "LAGGING"]:
            q_data = quads.get(q_name, {})
            h5 = q_data.get("horizons", {}).get("5d", {})
            h20 = q_data.get("horizons", {}).get("20d", {})
            h60 = q_data.get("horizons", {}).get("60d", {})

            def fmt_val(v, suffix=""):
                if v is None: return "N/A"
                sign = "+" if isinstance(v, (int, float)) and v > 0 else ""
                return f"{sign}{v}{suffix}"

            s_cnt = q_data.get("sample_count", 0)
            ret_5 = fmt_val(h5.get("mean_forward_return"), "%")
            a_5 = fmt_val(h5.get("mean_forward_alpha"), "%")
            w_5 = fmt_val(h5.get("outperformance_rate_pct"), "%")
            ret_20 = fmt_val(h20.get("mean_forward_return"), "%")
            a_20 = fmt_val(h20.get("mean_forward_alpha"), "%")
            w_20 = fmt_val(h20.get("outperformance_rate_pct"), "%")
            a_60 = fmt_val(h60.get("mean_forward_alpha"), "%")
            ir_20 = fmt_val(h20.get("information_ratio"))

            lines.append(f"| **{q_name}** | {s_cnt} | {ret_5} | {a_5} | {w_5} | {ret_20} | {a_20} | {w_20} | {a_60} | {ir_20} |")

        lines.append("")

        # Section 2: Rotation Transition Triggers
        lines.append("## 2. ROTATION TRANSITION TRIGGER PERFORMANCE")
        lines.append("| Transition Trigger Event | Sample Count | 5D Alpha | 5D Win % | 20D Alpha | 20D Win % |")
        lines.append("|:---|:---:|:---:|:---:|:---:|:---:|")

        for trig, t_data in trans.get("key_trigger_forward_performance", {}).items():
            cnt = t_data.get("sample_count", 0)
            h5 = t_data.get("horizons", {}).get("5d", {})
            h20 = t_data.get("horizons", {}).get("20d", {})

            def fmt_num(v, s=""):
                if v is None: return "N/A"
                sign = "+" if isinstance(v, (int, float)) and v > 0 else ""
                return f"{sign}{v}{s}"

            a5 = fmt_num(h5.get("mean_alpha"), "%")
            w5 = fmt_num(h5.get("win_rate_pct"), "%")
            a20 = fmt_num(h20.get("mean_alpha"), "%")
            w20 = fmt_num(h20.get("win_rate_pct"), "%")
            lines.append(f"| `{trig}` | {cnt} | {a5} | {w5} | {a20} | {w20} |")

        lines.append("")

        # Section 3: Signal Persistence & Whipsaws
        lines.append("## 3. SIGNAL PERSISTENCE & WHIPSAW STATISTICS")
        lines.append(f"- **Overall Whipsaw / False Transition Rate:** {whip.get('overall_whipsaw_rate_pct')}% ({whip.get('total_whipsaws')} / {whip.get('total_transitions')} transitions reversed within $\\le 3$ sessions)")
        lines.append("")
        lines.append("| Quadrant | Total Regimes | Mean Duration (Sessions) | Mean Duration (Weeks) | Max Streak (Sessions) |")
        lines.append("|:---|:---:|:---:|:---:|:---:|")

        for q, p in pers.items():
            lines.append(f"| **{q}** | {p.get('total_streaks')} | {p.get('mean_duration_sessions')}d | {p.get('mean_duration_weeks')}w | {p.get('max_duration_sessions')}d |")

        lines.append("")

        # Section 4: Composite Score Quintiles
        lines.append("## 4. COMPOSITE SCORE PERFORMANCE BY TIER (MONOTONICITY)")
        lines.append("| Composite Score Tier | Score Range | Samples | 5D Alpha | 5D Win % | 20D Alpha | 20D Win % |")
        lines.append("|:---|:---:|:---:|:---:|:---:|:---:|:---:|")

        for t_name, t_info in tiers.items():
            rng = t_info.get("score_range")
            cnt = t_info.get("sample_count")
            h5 = t_info.get("horizons", {}).get("5d", {})
            h20 = t_info.get("horizons", {}).get("20d", {})

            def fmt_t(v, s=""):
                if v is None: return "N/A"
                sign = "+" if isinstance(v, (int, float)) and v > 0 else ""
                return f"{sign}{v}{s}"

            a5 = fmt_t(h5.get("mean_alpha"), "%")
            w5 = fmt_t(h5.get("win_rate_pct"), "%")
            a20 = fmt_t(h20.get("mean_alpha"), "%")
            w20 = fmt_t(h20.get("win_rate_pct"), "%")

            clean_name = t_name.replace("_", " ")
            lines.append(f"| **{clean_name}** | {rng} | {cnt} | {a5} | {w5} | {a20} | {w20} |")

        return "\n".join(lines)
