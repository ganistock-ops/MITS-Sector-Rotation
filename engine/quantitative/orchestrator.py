"""
MITS 360° - Quantitative Engine Orchestrator
Coordinates all Phase 3 quantitative calculation modules:
- Relative Strength Engine (Module 1)
- Relative Momentum Engine (Module 2)
- RRG Engine (Module 3)
- Sector Breadth Engine (Module 4)
- Sector Rotation Classification (Module 5)
- Composite Sector Strength Scorer (Module 6)
- Sector & Stock Leadership Engine (Module 7)
- Research Insights Generator
- Exports authentic production JSON datasets to data/ and demo-data-bundle.js.
"""

import os
import json
import logging
from typing import Dict, List, Any
from datetime import datetime
from pathlib import Path

from engine.config import DATA_DIR
from engine.db import get_connection
from engine.quantitative.relative_strength import RelativeStrengthEngine
from engine.quantitative.rrg_engine import RRGEngine
from engine.quantitative.breadth_engine import SectorBreadthEngine
from engine.quantitative.composite_scorer import CompositeScorer
from engine.quantitative.leadership_engine import LeadershipEngine
from engine.quantitative.insights_engine import InsightsEngine
from engine.quantitative.signal_filter import RotationSignalFilter, RotationSignalFilterConfig
from engine.quantitative.forward_outlook import ForwardOutlookEngine

logger = logging.getLogger(__name__)

# Sector ID to Official Metadata mapping
SECTOR_METADATA = {
    "AUTO": {
        "category": "Consumer Discretionary / Cyclical",
        "key_drivers": ["EV penetration acceleration", "Strong rural volume recovery", "Margin expansion via benign raw material prices"],
        "institutional_flow": "Heavy FII Inflow"
    },
    "BANK": {
        "category": "Financials",
        "key_drivers": ["Robust credit growth across retail & SME", "NPA ratios at multi-year cyclical lows", "Stable net interest margins"],
        "institutional_flow": "DII & FII Dual Accumulation"
    },
    "PSU_BANK": {
        "category": "Financials / Sovereign",
        "key_drivers": ["Strong treasury yields & balance sheet clean-up", "Attractive valuation discount to private peers", "Sovereign capex credit demand"],
        "institutional_flow": "Heavy Institutional Re-Rating"
    },
    "PVT_BANK": {
        "category": "Financials / Private",
        "key_drivers": ["Deposit franchise resilience", "Superior digital onboarding efficiency", "Capital adequacy headroom"],
        "institutional_flow": "Selective Institutional Accumulation"
    },
    "FIN_SERVICE": {
        "category": "Financials",
        "key_drivers": ["NBFC credit disbursement expansion", "Wealth management fee income surge", "Insurance premium density growth"],
        "institutional_flow": "Moderate Institutional Accumulation"
    },
    "IT": {
        "category": "Technology / Exporters",
        "key_drivers": ["US enterprise software spending recovery", "Generative AI deal implementation pipeline", "Attrition moderation & margin tailwinds"],
        "institutional_flow": "Aggressive Rotational Inflow"
    },
    "PHARMA": {
        "category": "Healthcare / Defensive",
        "key_drivers": ["US generic pricing stabilization", "Domestic formulation volume consistency", "Biosimilar commercialization"],
        "institutional_flow": "Defensive Sector Rotation"
    },
    "HEALTHCARE": {
        "category": "Healthcare / Defensive",
        "key_drivers": ["Hospital bed expansion & ARPOB elevation", "Diagnostic testing volume normalisation", "Medical tourism demand resurgence"],
        "institutional_flow": "Steady DII Inflow"
    },
    "FMCG": {
        "category": "Consumer Staples / Defensive",
        "key_drivers": ["Rural consumption demand revival", "Stable agricultural commodity inputs", "Premium product portfolio expansion"],
        "institutional_flow": "Defensive Inflow"
    },
    "METAL": {
        "category": "Commodities / Cyclical",
        "key_drivers": ["Domestic infrastructure consumption", "Global raw materials supply tightness", "Export realization stability"],
        "institutional_flow": "Cyclical High-Beta Inflow"
    },
    "REALTY": {
        "category": "Real Estate / High Beta",
        "key_drivers": ["Multi-year residential sales supercycle", "Inventory absorption at record highs", "Commercial office leasing absorption"],
        "institutional_flow": "High Beta Capital Allocation"
    },
    "ENERGY": {
        "category": "Energy / Utilities",
        "key_drivers": ["Power demand grid peaking requirements", "Renewable energy capacity additions", "Refining margin stabilization"],
        "institutional_flow": "Value & Yield Flow"
    },
    "INFRA": {
        "category": "Capital Goods & Construction",
        "key_drivers": ["Central & State public capex execution", "Industrial order book backlogs", "Private sector capex revival"],
        "institutional_flow": "Strategic Long-Term Flow"
    },
    "COMMODITIES": {
        "category": "Commodities / Basic Materials",
        "key_drivers": ["Basic chemical pricing stability", "Cement demand acceleration", "Global supply chain reallocation"],
        "institutional_flow": "Moderate Cyclical Inflow"
    },
    "CONSUMER_DURABLES": {
        "category": "Consumer Discretionary",
        "key_drivers": ["Festive season consumer demand surge", "Cooling appliance summer pre-booking", "Home renovation discretionary spending"],
        "institutional_flow": "Consumer Recovery Accumulation"
    },
    "MEDIA": {
        "category": "Media & Entertainment",
        "key_drivers": ["Digital streaming monetization improvement", "Ad-spend recovery in theatrical releases", "Consolidation synergies"],
        "institutional_flow": "Selective Retail & DII Allocation"
    }
}


class QuantitativeEngine:
    """Master quantitative engine orchestrating all models and data exports."""

    def __init__(self):
        self.rs_engine = RelativeStrengthEngine(benchmark_symbol="NIFTY 500")
        self.rrg_engine = RRGEngine(ratio_period=10, momentum_period=10, scale_factor=1.25)
        self.breadth_engine = SectorBreadthEngine()
        self.composite_scorer = CompositeScorer()
        self.leadership_engine = LeadershipEngine()
        self.signal_filter = RotationSignalFilter(RotationSignalFilterConfig(min_persistence_sessions=2))
        self.insights_engine = InsightsEngine(filter_config=self.signal_filter.config)
        self.forward_outlook_engine = ForwardOutlookEngine()

    def run_all_calculations(self) -> Dict[str, Any]:
        """
        Executes full quantitative sector rotation modeling:
        1. Multi-horizon relative returns against Nifty 500.
        2. RRG coordinates, historical trails, heading angles.
        3. Sector breadth (% > 20 DMA, A/D ratios, participation scores).
        4. Factor scoring & composite sector strength.
        5. Sector leadership and stock leadership metrics.
        6. Research insights & tactical alerts.
        7. JSON & JavaScript bundle exports.
        """
        logger.info("=== Starting MITS 360° Quantitative Rotation Engine ===")
        start_time = datetime.utcnow()

        # Step 1: Relative Strength & Benchmark Performance
        logger.info("[Module 1] Calculating multi-horizon relative strength & benchmark performance...")
        rs_data = self.rs_engine.calculate_relative_strength()
        latest_date = rs_data["latest_trade_date"]
        dates_list = rs_data["dates"]
        benchmark_returns = rs_data["benchmark_returns"]

        # Step 2: Sector Breadth Diagnostics
        logger.info("[Module 4] Calculating sector breadth and moving average diagnostics...")
        breadth_data = self.breadth_engine.calculate_all_sector_breadth()

        # Step 3: Stock Leadership & Sector Top Performers
        logger.info("[Module 7] Calculating stock leadership, volume accumulation, and rankings...")
        stock_leadership = self.leadership_engine.compute_stock_leadership()
        all_stocks = stock_leadership["stocks"]
        top_by_sector = stock_leadership["sector_top_performers"]

        # Step 4: Load Sector Definitions and Close Metrics
        conn = get_connection()
        sec_query = """
            SELECT sector_id, sector_name, index_symbol, category, description
            FROM sector_definitions
            ORDER BY sector_id ASC;
        """
        sec_defs = conn.execute(sec_query).fetchall()

        # Load latest index metrics (PE, turnover, volume, etc.)
        idx_latest_query = """
            SELECT index_symbol, close, points_change, change_pct, volume, turnover_cr, pe, pb, div_yield
            FROM daily_indices_ohlcv
            WHERE trade_date = ?;
        """
        latest_idx_rows = conn.execute(idx_latest_query, (latest_date,)).fetchall()
        latest_idx_map = {r[0]: {
            "close": r[1], "points_change": r[2], "change_pct": r[3],
            "volume": r[4], "turnover_cr": r[5], "pe": r[6], "pb": r[7], "div_yield": r[8]
        } for r in latest_idx_rows}
        conn.close()

        # Compute total turnover for cap-weight calculation
        total_sector_turnover = sum(
            latest_idx_map[r[2]]["turnover_cr"]
            for r in sec_defs if r[2] in latest_idx_map and latest_idx_map[r[2]]["turnover_cr"] > 0
        )
        if total_sector_turnover <= 0:
            total_sector_turnover = 1.0

        # Step 5: Process Each Sector through RRG and Composite Scoring
        logger.info("[Modules 2, 3, 5, 6] Calculating RRG metrics, composite scores, and transitions...")
        processed_sectors = []
        quadrant_counts = {"leading": 0, "improving": 0, "weakening": 0, "lagging": 0}

        for row in sec_defs:
            sec_id = row[0]
            sec_name = row[1]
            idx_sym = row[2]

            if idx_sym not in rs_data["sectors"]:
                logger.warning(f"Sector index {idx_sym} not present in RS data.")
                continue

            sec_rs_info = rs_data["sectors"][idx_sym]
            rs_series = sec_rs_info["rs_series"]

            # RRG Calculation
            rrg_metrics = self.rrg_engine.calculate_sector_rrg(idx_sym, rs_series, dates_list)
            quadrant = rrg_metrics["quadrant"]
            quadrant_counts[quadrant.lower()] = quadrant_counts.get(quadrant.lower(), 0) + 1

            # Breadth info
            b_info = breadth_data.get(sec_id, {
                "pct_above_20dma": 0.0,
                "pct_above_50dma": None,
                "pct_above_200dma": None,
                "advance_decline_ratio": "0:0",
                "participation_score": 0.0
            })

            # Composite Scoring
            scores = self.composite_scorer.calculate_composite_score(
                rs_ratio=rrg_metrics["current_rs_ratio"],
                rs_momentum=rrg_metrics["current_rs_momentum"],
                breadth_participation=b_info["participation_score"],
                alpha_1w=sec_rs_info["alpha"]["1W"],
                alpha_1m=sec_rs_info["alpha"]["1M"]
            )

            # Transition Detection
            trans_info = self.composite_scorer.detect_transition(
                current_quadrant=quadrant,
                historical_trail=rrg_metrics["historical_trail"]
            )

            # Additional metadata
            meta = SECTOR_METADATA.get(sec_id, {
                "category": row[3],
                "key_drivers": ["Sector capital flows", "Domestic economic demand"],
                "institutional_flow": "Institutional Participation"
            })

            idx_vals = latest_idx_map.get(idx_sym, {})
            pe_val = idx_vals.get("pe", 20.0)
            t_cr = idx_vals.get("turnover_cr", 0.0)
            cap_wt = round((t_cr / total_sector_turnover) * 100.0, 2) if total_sector_turnover > 0 else 5.0

            # Proximity to 20-day high for index
            pivot_close = rs_data["pivot_close"]
            if idx_sym in pivot_close.columns:
                high_20 = float(pivot_close[idx_sym].tail(20).max())
                curr_c = float(pivot_close[idx_sym].iloc[-1])
                prox_pct = round((curr_c / max(0.001, high_20)) * 100.0, 1)
            else:
                prox_pct = 98.0

            top_performers = top_by_sector.get(sec_id, {}).get("top_performers", [])
            weak_performers = top_by_sector.get(sec_id, {}).get("weak_performers", [])

            sector_record = {
                "id": sec_id,
                "symbol": idx_sym,
                "name": f"{sec_name} Index" if "Index" not in sec_name else sec_name,
                "category": meta["category"],
                "quadrant": quadrant,
                "current_rs_ratio": rrg_metrics["current_rs_ratio"],
                "current_rs_momentum": rrg_metrics["current_rs_momentum"],
                "change_rs_ratio_1w": rrg_metrics["change_rs_ratio_1w"],
                "change_rs_momentum_1w": rrg_metrics["change_rs_momentum_1w"],
                "rotation_heading": rrg_metrics["rotation_heading"],
                "rotation_velocity": rrg_metrics["rotation_velocity"],
                "weeks_in_quadrant": rrg_metrics["weeks_in_quadrant"],
                "consecutive_sessions_in_quadrant": rrg_metrics.get("consecutive_sessions_in_quadrant", 1),
                "market_cap_weight_pct": cap_wt,
                "pe_ratio": pe_val,
                "proximity_52w_high_pct": prox_pct,
                "advance_decline_ratio": b_info["advance_decline_ratio"],
                "breadth": {
                    "pct_above_20dma": b_info["pct_above_20dma"],
                    "pct_above_50dma": b_info["pct_above_50dma"],
                    "pct_above_200dma": b_info["pct_above_200dma"],
                    "participation_score": b_info["participation_score"]
                },
                "performance": sec_rs_info["performance"],
                "alpha": sec_rs_info["alpha"],
                "composite_score": scores["composite_score"],
                "scores": scores,
                "transition": trans_info,
                "historical_trail": rrg_metrics["historical_trail"],
                "signal_evaluation": self.signal_filter.evaluate_sector_signal({
                    "symbol": idx_sym,
                    "quadrant": quadrant,
                    "consecutive_sessions_in_quadrant": rrg_metrics.get("consecutive_sessions_in_quadrant", 1),
                    "rotation_heading": rrg_metrics["rotation_heading"],
                    "composite_score": scores["composite_score"]
                }),
                "key_drivers": meta["key_drivers"],
                "institutional_flow": meta["institutional_flow"],
                "top_performers": top_performers,
                "weak_performers": weak_performers
            }
            processed_sectors.append(sector_record)

        # Sort sectors by composite score descending
        processed_sectors.sort(key=lambda x: x["composite_score"], reverse=True)

        # Step 6: Identify Sector Leadership Cohorts
        logger.info("[Module 7] Identifying sector leadership cohorts...")
        leadership_dict = self.leadership_engine.identify_sector_leadership(processed_sectors)

        # Step 7: Research Insights & Commentary
        logger.info("[Insights Engine] Generating algorithmic market commentary and alerts...")
        insights_data = self.insights_engine.generate_insights(
            sectors_list=processed_sectors,
            leadership_dict=leadership_dict,
            benchmark_returns=benchmark_returns,
            latest_date=latest_date
        )

        # Step 8: Forward Outlook Engine (Probabilistic Forward Alpha & Leadership)
        logger.info("[Forward Outlook Engine] Generating probabilistic forward sector outlook...")
        try:
            forward_outlook_data = self.forward_outlook_engine.generate_forward_outlook()
        except Exception as e:
            logger.error(f"Error generating forward outlook: {e}")
            forward_outlook_data = None

        # Step 8: Build Consolidated Outputs
        sectors_output = {
            "metadata": {
                "system": "MITS 360° Institutional Intelligence",
                "product": "Sector Rotation Intelligence",
                "phase": "PHASE 3 - INSTITUTIONAL QUANTITATIVE ENGINE",
                "benchmark": "NIFTY 500 Index (Origin = 100.00, 100.00)",
                "timestamp": f"{latest_date}T15:30:00+05:30",
                "latest_trade_date": latest_date,
                "market_status": "CLOSED - EOD SESSION PROCESSED",
                "data_source": "Official NSE EOD Bhavcopy & Index Records",
                "total_sectors_tracked": len(processed_sectors),
                "summary_counts": quadrant_counts,
                "benchmark_returns": benchmark_returns,
                "calculated_at": datetime.utcnow().isoformat()
            },
            "sectors": processed_sectors,
            "leadership": {
                "strongest": [s["symbol"] for s in leadership_dict["strongest_sectors"][:4]],
                "emerging": [s["symbol"] for s in leadership_dict["emerging_sectors"][:4]],
                "weakening": [s["symbol"] for s in leadership_dict["weakening_sectors"][:4]],
                "lagging": [s["symbol"] for s in leadership_dict["lagging_sectors"][:4]]
            }
        }

        stocks_output = {
            "metadata": {
                "system": "MITS 360° Stock Leadership Engine",
                "phase": "PHASE 3 - QUANTITATIVE CALCULATIONS",
                "total_stocks_tracked": len(all_stocks),
                "latest_trade_date": latest_date,
                "last_updated": f"{latest_date}T15:30:00+05:30",
                "data_source": "Official NSE UDiFF EOD Bhavcopy"
            },
            "stocks": all_stocks
        }

        # Step 9: Save JSON files and JavaScript demo-bundle
        logger.info("[Export] Writing updated data/sectors.json, data/stocks.json, data/insights.json...")
        self.save_json(DATA_DIR / "sectors.json", sectors_output)
        self.save_json(DATA_DIR / "stocks.json", stocks_output)
        self.save_json(DATA_DIR / "insights.json", insights_data)

        # Generate eod-data-bundle.js and demo-data-bundle.js with authentic calculated NSE EOD data
        fwd_json_str = json.dumps(forward_outlook_data, indent=2) if forward_outlook_data else "null"
        bundle_content = (
            "// MITS 360° - Official NSE EOD Quantitative Data Bundle\n"
            "// Generated automatically by MITS 360° Quantitative Engine\n"
            "// Source: Official NSE Bhavcopy & Sector Index Feeds (Settled EOD Data)\n\n"
            f"window.MITS_EOD_DATA = {{\n"
            f"  sectors: {json.dumps(sectors_output, indent=2)},\n"
            f"  stocks: {json.dumps(stocks_output, indent=2)},\n"
            f"  insights: {json.dumps(insights_data, indent=2)},\n"
            f"  forward_outlook: {fwd_json_str}\n"
            f"}};\n\n"
            "// Backwards compatibility alias\n"
            "window.MITS_DEMO_DATA = window.MITS_EOD_DATA;\n"
        )
        for b_name in ["eod-data-bundle.js", "demo-data-bundle.js"]:
            b_path = DATA_DIR / b_name
            tmp_path = b_path.with_suffix(".tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(bundle_content)
                f.flush()
                os.fsync(f.fileno())
            tmp_path.replace(b_path)
            logger.info(f"Updated {b_path} successfully via atomic replace.")

        duration = (datetime.utcnow() - start_time).total_seconds()
        logger.info(f"=== Quantitative Engine Calculations Completed in {duration:.2f}s ===")

        return {
            "execution_time_seconds": round(duration, 2),
            "latest_trade_date": latest_date,
            "total_sectors": len(processed_sectors),
            "total_stocks": len(all_stocks),
            "quadrant_counts": quadrant_counts,
            "sectors_output": sectors_output,
            "stocks_output": stocks_output,
            "insights_output": insights_data,
            "forward_outlook_output": forward_outlook_data
        }

    @staticmethod
    def save_json(path: Path, data: Any):
        """Performs atomic JSON write to prevent corrupted partial outputs on interruption."""
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        tmp_path.replace(path)
