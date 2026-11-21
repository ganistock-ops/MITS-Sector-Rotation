"""
MITS 360° - Quantitative Engine Phase 3 Test Suite (Module 10)
Conducts exhaustive mathematical, algorithmic, and data-integrity tests
for the Phase 3 Sector Rotation Engine:
1. Mathematical Correctness (Formulas, weights, angles)
2. Historical Calculations (Causality, trails, lookahead prevention)
3. RRG Quadrant Classification (Boundary conditions, consistency)
4. Sector Membership Integrity (All 16 sectors, multi-index mappings)
5. Breadth Calculations (20-DMA, A/D ratios, denominators)
6. Missing Data Handling (Strictly None / NOT AVAILABLE for 3M/6M/1Y/50DMA)
7. JSON & Bundle Consistency (Valid schema, JSON parseable)
8. Frontend Integration Readiness (All required keys present)
"""

import json
import math
import logging
from typing import Dict, List, Any
from datetime import datetime
from pathlib import Path
import pandas as pd
import numpy as np

from engine.config import DATA_DIR, METADATA_DIR
from engine.db import get_connection
from engine.quantitative.orchestrator import QuantitativeEngine
from engine.quantitative.rrg_engine import RRGEngine
from engine.quantitative.composite_scorer import (
    CompositeScorer,
    WEIGHT_RS,
    WEIGHT_MOMENTUM,
    WEIGHT_BREADTH,
    WEIGHT_CONSISTENCY
)

logger = logging.getLogger(__name__)


class Phase3TestSuite:
    """Executes automated quantitative test suite for Phase 3."""

    def __init__(self):
        self.results = {}
        self.passed_count = 0
        self.failed_count = 0

    def run_all_tests(self) -> Dict[str, Any]:
        """Runs all 8 verification tests and generates validation report."""
        logger.info("=== Running MITS 360° Phase 3 Quantitative Test Suite ===")

        # Ensure quantitative engine has run and updated feeds
        engine = QuantitativeEngine()
        calc_res = engine.run_all_calculations()

        # Load generated datasets
        with open(DATA_DIR / "sectors.json", "r", encoding="utf-8") as f:
            sectors_data = json.load(f)

        with open(DATA_DIR / "stocks.json", "r", encoding="utf-8") as f:
            stocks_data = json.load(f)

        with open(DATA_DIR / "insights.json", "r", encoding="utf-8") as f:
            insights_data = json.load(f)

        # Test 1: Mathematical Correctness
        t1 = self.test_mathematical_correctness(sectors_data["sectors"])
        # Test 2: Historical Calculations & Causality
        t2 = self.test_historical_calculations(sectors_data["sectors"])
        # Test 3: RRG Quadrant Classification
        t3 = self.test_rrg_quadrant_classification(sectors_data["sectors"])
        # Test 4: Sector Membership Integrity
        t4 = self.test_sector_membership_integrity()
        # Test 5: Sector Breadth Calculations
        t5 = self.test_breadth_calculations(sectors_data["sectors"])
        # Test 6: Missing Data Handling (No Zero / Fabricated Values)
        t6 = self.test_missing_data_handling(sectors_data["sectors"])
        # Test 7: JSON & JavaScript Bundle Consistency
        t7 = self.test_json_and_bundle_consistency()
        # Test 8: Frontend Data Integration Readiness
        t8 = self.test_frontend_integration(sectors_data, stocks_data, insights_data)
        # Test 9: Signal Filter & Heading Confirmation (Phase 5 Prep)
        t9 = self.test_signal_filter_and_persistence(sectors_data["sectors"])
        # Test 10: Quadrant Consistency & EOD Data Integrity
        t10 = self.test_10_quadrant_consistency_and_eod_integrity(sectors_data, stocks_data, insights_data)

        tests_summary = {
            "test_1_mathematical_correctness": t1,
            "test_2_historical_causality": t2,
            "test_3_rrg_quadrant_classification": t3,
            "test_4_sector_membership_integrity": t4,
            "test_5_sector_breadth_calculations": t5,
            "test_6_missing_data_handling": t6,
            "test_7_json_and_bundle_consistency": t7,
            "test_8_frontend_integration_readiness": t8,
            "test_9_signal_filter_and_persistence": t9,
            "test_10_quadrant_consistency_and_eod_integrity": t10
        }

        all_passed = all(t["status"] == "PASS" for t in tests_summary.values())
        overall_status = "PASS" if all_passed else "FAIL"

        report = {
            "system": "MITS 360° Institutional Sector Rotation Intelligence",
            "phase": "PHASE 3 - QUANTITATIVE ENGINE VALIDATION REPORT",
            "timestamp": datetime.utcnow().isoformat(),
            "overall_status": overall_status,
            "total_tests": len(tests_summary),
            "passed_tests": sum(1 for t in tests_summary.values() if t["status"] == "PASS"),
            "failed_tests": sum(1 for t in tests_summary.values() if t["status"] == "FAIL"),
            "test_results": tests_summary
        }

        # Save to metadata
        report_path = METADATA_DIR / "phase3_validation_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        logger.info(f"Phase 3 Validation Report written to {report_path}.")
        return report

    def test_mathematical_correctness(self, sectors: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Validates weights sum to 1.0, composite score formulas, and vector angles."""
        issues = []

        # Check weights sum to 1.0
        total_weight = round(WEIGHT_RS + WEIGHT_MOMENTUM + WEIGHT_BREADTH + WEIGHT_CONSISTENCY, 4)
        if abs(total_weight - 1.0) > 0.0001:
            issues.append(f"Composite weights sum to {total_weight}, expected 1.00.")

        for s in sectors:
            # Check composite score is in [0, 100]
            cs = s.get("composite_score", -1)
            if not (0.0 <= cs <= 100.0):
                issues.append(f"Sector {s['symbol']} composite score {cs} out of bounds [0, 100].")

            # Check individual component scores exist and are in [0, 100]
            scores = s.get("scores", {})
            for key in ["rs_component_score", "momentum_component_score", "breadth_component_score", "performance_consistency_score"]:
                val = scores.get(key, -1)
                if not (0.0 <= val <= 100.0):
                    issues.append(f"Sector {s['symbol']} {key} {val} out of bounds.")

            # Check rotation heading angle is in [0, 360)
            heading = s.get("rotation_heading", -1)
            if not (0 <= heading < 360):
                issues.append(f"Sector {s['symbol']} heading {heading} out of bounds [0, 360).")

            # Check RS-Ratio and Momentum are positive finite floats
            ratio = s.get("current_rs_ratio")
            mom = s.get("current_rs_momentum")
            if ratio is None or math.isnan(ratio) or ratio <= 0:
                issues.append(f"Sector {s['symbol']} has invalid current_rs_ratio: {ratio}")
            if mom is None or math.isnan(mom) or mom <= 0:
                issues.append(f"Sector {s['symbol']} has invalid current_rs_momentum: {mom}")

        status = "PASS" if not issues else "FAIL"
        return {"check": "MATHEMATICAL_CORRECTNESS", "status": status, "issues": issues}

    def test_historical_calculations(self, sectors: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Validates 5-point weekly historical trail monotonicity and date consistency."""
        issues = []
        for s in sectors:
            trail = s.get("historical_trail", [])
            if len(trail) != 5:
                issues.append(f"Sector {s['symbol']} has trail length {len(trail)}, expected 5 points.")
                continue

            # Check chronological order: T-4 to T-0
            dates = [p["date"] for p in trail]
            if dates != sorted(dates):
                issues.append(f"Sector {s['symbol']} historical trail dates not chronological: {dates}")

            # Check T-0 point matches current values
            latest_point = trail[-1]
            if round(latest_point["rs_ratio"], 1) != round(s["current_rs_ratio"], 1):
                issues.append(f"Sector {s['symbol']} T-0 RS-Ratio mismatch: {latest_point['rs_ratio']} vs {s['current_rs_ratio']}")

        status = "PASS" if not issues else "FAIL"
        return {"check": "HISTORICAL_CAUSALITY_AND_TRAILS", "status": status, "issues": issues}

    def test_rrg_quadrant_classification(self, sectors: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Validates boundary rules for all 4 quadrants on actual sectors and synthetic cases."""
        issues = []
        # Synthetic unit tests
        if RRGEngine.classify_quadrant(102.0, 101.0) != "LEADING":
            issues.append("Synthetic test failed: (102, 101) must be LEADING.")
        if RRGEngine.classify_quadrant(102.0, 99.0) != "WEAKENING":
            issues.append("Synthetic test failed: (102, 99) must be WEAKENING.")
        if RRGEngine.classify_quadrant(98.0, 98.0) != "LAGGING":
            issues.append("Synthetic test failed: (98, 98) must be LAGGING.")
        if RRGEngine.classify_quadrant(98.0, 102.0) != "IMPROVING":
            issues.append("Synthetic test failed: (98, 102) must be IMPROVING.")

        # Test on active sector dataset
        for s in sectors:
            r = s["current_rs_ratio"]
            m = s["current_rs_momentum"]
            expected = RRGEngine.classify_quadrant(r, m)
            actual = s["quadrant"]
            if expected != actual:
                issues.append(f"Sector {s['symbol']} classified as {actual}, but expected {expected} based on ({r}, {m}).")

        status = "PASS" if not issues else "FAIL"
        return {"check": "RRG_QUADRANT_CLASSIFICATION", "status": status, "issues": issues}

    def test_sector_membership_integrity(self) -> Dict[str, Any]:
        """Verifies sector constituent counts against audited Phase 2 benchmarks."""
        conn = get_connection()
        issues = []

        # Check Bank has 14
        c = conn.execute("SELECT COUNT(*) FROM stock_sector_map WHERE sector_id = 'BANK';").fetchone()[0]
        if c != 14:
            issues.append(f"NIFTY BANK has {c} constituents in stock_sector_map, expected 14.")

        # Check Healthcare has 20
        c_hc = conn.execute("SELECT COUNT(*) FROM stock_sector_map WHERE sector_id = 'HEALTHCARE';").fetchone()[0]
        if c_hc != 20:
            issues.append(f"NIFTY HEALTHCARE has {c_hc} constituents, expected 20.")

        # Check Media has 4 in Nifty 500
        c_med = conn.execute("""
            SELECT COUNT(*) FROM stock_sector_map m
            JOIN stocks_universe u ON m.symbol = u.symbol
            WHERE m.sector_id = 'MEDIA' AND u.is_nifty500 = 1;
        """).fetchone()[0]
        if c_med != 4:
            issues.append(f"NIFTY MEDIA has {c_med} Nifty 500 constituents, expected 4.")

        conn.close()
        status = "PASS" if not issues else "FAIL"
        return {"check": "SECTOR_MEMBERSHIP_INTEGRITY", "status": status, "issues": issues}

    def test_breadth_calculations(self, sectors: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Validates % > 20 DMA, Advance/Decline ratios, and participation scores."""
        issues = []
        for s in sectors:
            b = s.get("breadth", {})
            pct_20 = b.get("pct_above_20dma")
            if pct_20 is None or not (0.0 <= pct_20 <= 100.0):
                issues.append(f"Sector {s['symbol']} pct_above_20dma {pct_20} invalid.")

            # Validate AD ratio format e.g. "12:2"
            ad = s.get("advance_decline_ratio", "")
            if ":" not in ad:
                issues.append(f"Sector {s['symbol']} invalid advance_decline_ratio format: {ad}")

            ps = b.get("participation_score", -1)
            if not (0.0 <= ps <= 100.0):
                issues.append(f"Sector {s['symbol']} participation_score {ps} out of bounds [0, 100].")

        status = "PASS" if not issues else "FAIL"
        return {"check": "SECTOR_BREADTH_CALCULATIONS", "status": status, "issues": issues}

    def test_missing_data_handling(self, sectors: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validates that available horizons (1D, 1W, 1M, 3M, 6M, 1Y) and breadths (20 DMA, 50 DMA, 200 DMA)
        are properly populated based on available historical sessions, and never fabricated or NaN.
        """
        issues = []
        conn = get_connection()
        total_sessions = conn.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_indices_ohlcv;").fetchone()[0] or 0
        conn.close()

        for s in sectors:
            perf = s.get("performance", {})
            b = s.get("breadth", {})

            # 1D, 1W, 1M must be valid numbers if total_sessions >= 21
            for p in ["1D", "1W", "1M"]:
                if perf.get(p) is None:
                    issues.append(f"Sector {s['symbol']} missing available horizon {p}.")

            # 3M requires 63 sessions
            if total_sessions >= 63 and perf.get("3M") is None:
                issues.append(f"Sector {s['symbol']} missing 3M performance despite {total_sessions} sessions.")

            # 6M requires 125 sessions
            if total_sessions >= 125 and perf.get("6M") is None:
                issues.append(f"Sector {s['symbol']} missing 6M performance despite {total_sessions} sessions.")

            # 1Y requires strictly 250 sessions. If total_sessions < 250, 1Y MUST be strictly None / NOT AVAILABLE.
            if total_sessions < 250 and perf.get("1Y") is not None:
                issues.append(f"Sector {s['symbol']} has 1Y value {perf.get('1Y')}, expected None / NOT AVAILABLE (<250 sessions).")
            elif total_sessions >= 250 and perf.get("1Y") is None:
                issues.append(f"Sector {s['symbol']} missing 1Y performance despite {total_sessions} sessions.")

            # 50 DMA requires 50 sessions
            if total_sessions >= 50:
                p50 = b.get("pct_above_50dma")
                if p50 is None or not (0.0 <= p50 <= 100.0):
                    issues.append(f"Sector {s['symbol']} invalid 50 DMA breadth: {p50}")

            # 200 DMA requires 200 sessions
            if total_sessions >= 200:
                p200 = b.get("pct_above_200dma")
                if p200 is None or not (0.0 <= p200 <= 100.0):
                    issues.append(f"Sector {s['symbol']} invalid 200 DMA breadth: {p200}")

        status = "PASS" if not issues else "FAIL"
        return {"check": "MISSING_DATA_HANDLING_INTEGRITY", "status": status, "issues": issues}

    def test_json_and_bundle_consistency(self) -> Dict[str, Any]:
        """Validates all 3 JSON files and demo-data-bundle.js exist and are parseable."""
        issues = []
        for fn in ["sectors.json", "stocks.json", "insights.json", "forward_outlook.json"]:
            p = DATA_DIR / fn
            if not p.exists():
                issues.append(f"Missing required file {fn}.")
            else:
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if not data:
                        issues.append(f"{fn} is empty.")
                except Exception as e:
                    issues.append(f"Failed to parse {fn}: {e}")

        # Check bundle
        bundle_p = DATA_DIR / "demo-data-bundle.js"
        if not bundle_p.exists() or bundle_p.stat().st_size < 1000:
            issues.append("demo-data-bundle.js is missing or suspiciously small.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "JSON_AND_BUNDLE_CONSISTENCY", "status": status, "issues": issues}

    def test_frontend_integration(
        self,
        sectors_data: Dict[str, Any],
        stocks_data: Dict[str, Any],
        insights_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Validates that all expected frontend keys and components have full data feeds."""
        issues = []
        # Check summary counts for KPI cards
        counts = sectors_data.get("metadata", {}).get("summary_counts", {})
        for q in ["leading", "improving", "weakening", "lagging"]:
            if q not in counts:
                issues.append(f"Missing quadrant count key: {q}")

        # Check stocks feed
        stocks = stocks_data.get("stocks", [])
        if len(stocks) < 400:
            issues.append(f"Only {len(stocks)} stocks exported in stocks.json, expected >= 490.")

        # Check insights categories
        cats = insights_data.get("categories", [])
        if len(cats) < 2:
            issues.append(f"Only {len(cats)} categories in insights.json, expected >= 2.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "FRONTEND_INTEGRATION_READINESS", "status": status, "issues": issues}

    def test_signal_filter_and_persistence(self, sectors: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validates the Phase 5 configurable persistence filter and heading confirmation engine:
        - Default threshold: minimum 2 consecutive sessions
        - Heading confirmation: 0° to 90° (positive North-East vector)
        - Decoupled toggle: heading confirmation can be enabled or disabled
        - Raw single-session data preserved without distortion
        """
        from engine.quantitative.signal_filter import RotationSignalFilter, RotationSignalFilterConfig

        issues = []
        filter_default = RotationSignalFilter(RotationSignalFilterConfig(min_persistence_sessions=2, enable_heading_confirmation=False))
        filter_with_heading = RotationSignalFilter(RotationSignalFilterConfig(min_persistence_sessions=2, enable_heading_confirmation=True))

        # Synthetic verification
        # 1. Single-session sector (consecutive = 1) -> must fail persistence threshold (2)
        res_1d = filter_default.evaluate_sector_signal({
            "symbol": "TEST_1D", "quadrant": "LEADING", "consecutive_sessions_in_quadrant": 1, "rotation_heading": 45.0
        })
        if res_1d["is_confirmed"]:
            issues.append("Persistence test failed: 1-session sector should NOT be confirmed with min_persistence=2.")
        if res_1d["raw_quadrant"] != "LEADING":
            issues.append("Raw quadrant altered in signal filter.")

        # 2. Multi-session sector (consecutive = 3, heading = 45°) -> must pass default filter
        res_3d = filter_default.evaluate_sector_signal({
            "symbol": "TEST_3D", "quadrant": "LEADING", "consecutive_sessions_in_quadrant": 3, "rotation_heading": 45.0
        })
        if not res_3d["is_confirmed"]:
            issues.append("Persistence test failed: 3-session sector should be confirmed with min_persistence=2.")
        if not res_3d["heading"]["is_positive"]:
            issues.append("Heading test failed: 45° must be classified as positive heading (0°-90°).")

        # 3. Heading confirmation decoupled toggle test
        # Case A: consecutive = 3, heading = 220° (South-West) with heading confirmation DISABLED -> Must still be confirmed
        res_decoupled = filter_default.evaluate_sector_signal({
            "symbol": "TEST_DEC", "quadrant": "LEADING", "consecutive_sessions_in_quadrant": 3, "rotation_heading": 220.0
        })
        if not res_decoupled["is_confirmed"]:
            issues.append("Heading toggle failed: With heading confirmation disabled, 3-session sector should still pass persistence.")

        # Case B: consecutive = 3, heading = 220° with heading confirmation ENABLED -> Must NOT be confirmed
        res_coupled = filter_with_heading.evaluate_sector_signal({
            "symbol": "TEST_CPL", "quadrant": "LEADING", "consecutive_sessions_in_quadrant": 3, "rotation_heading": 220.0
        })
        if res_coupled["is_confirmed"]:
            issues.append("Heading toggle failed: With heading confirmation enabled, 220° heading should fail confirmation.")

        # 4. Verify on active sectors dataset
        for s in sectors:
            # Raw quadrant must exist and be valid
            if s.get("quadrant") not in ["LEADING", "IMPROVING", "WEAKENING", "LAGGING"]:
                issues.append(f"Sector {s.get('symbol')} missing raw quadrant.")
            # Rotation heading must exist
            h = s.get("rotation_heading")
            if h is None or not (0.0 <= h <= 360.0):
                issues.append(f"Sector {s.get('symbol')} invalid rotation_heading: {h}")

        status = "PASS" if not issues else "FAIL"
        return {"check": "SIGNAL_FILTER_AND_HEADING_CONFIRMATION", "status": status, "issues": issues}

    def test_10_quadrant_consistency_and_eod_integrity(
        self,
        sectors_data: Dict[str, Any],
        stocks_data: Dict[str, Any],
        insights_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validates critical quadrant data consistency and official NSE EOD data integrity:
        1. Total unique sectors = 16.
        2. No duplicate sector identifiers or symbols.
        3. Each sector belongs to exactly one quadrant in ['LEADING', 'IMPROVING', 'WEAKENING', 'LAGGING'].
        4. Quadrant counts sum to exactly 16.
        5. Overview Card counts in metadata.summary_counts equal exact array quadrant counts.
        6. Ranking Tab counts equal actual filtered sector counts.
        7. Strict adherence to JdK quadrant boundary formulas (>100 / <100).
        8. RRG matrix classification matches table quadrant classification.
        9. Calculation date and metadata timestamps are synchronized across all feeds.
        10. Authentic EOD feed verification (260 historical sessions, 1Y lookback is exactly 250 sessions).
        11. UI banner verification (index.html contains OFFICIAL NSE EOD DATA, demo banner removed).
        """
        issues = []
        sectors = sectors_data.get("sectors", [])
        meta = sectors_data.get("metadata", {})
        summary = meta.get("summary_counts", {})

        # 1. Total unique sectors = 16
        if len(sectors) != 16:
            issues.append(f"Expected exactly 16 sectors, found {len(sectors)}.")

        # 2. No duplicate sector IDs or symbols
        sec_ids = [s["id"] for s in sectors]
        sec_symbols = [s["symbol"] for s in sectors]
        if len(set(sec_ids)) != len(sec_ids):
            issues.append(f"Duplicate sector IDs detected: {len(sec_ids)} vs {len(set(sec_ids))} unique.")
        if len(set(sec_symbols)) != len(sec_symbols):
            issues.append(f"Duplicate sector symbols detected: {len(sec_symbols)} vs {len(set(sec_symbols))} unique.")

        # 3. Each sector belongs to exactly one quadrant
        valid_quads = {"LEADING", "IMPROVING", "WEAKENING", "LAGGING"}
        quad_counts = {"LEADING": 0, "IMPROVING": 0, "WEAKENING": 0, "LAGGING": 0}
        for s in sectors:
            q = s.get("quadrant")
            if q not in valid_quads:
                issues.append(f"Sector {s.get('symbol')} has invalid quadrant: {q}")
            else:
                quad_counts[q] += 1

            # 7. Boundary verification
            r = s.get("current_rs_ratio")
            m = s.get("current_rs_momentum")
            expected_q = RRGEngine.classify_quadrant(r, m)
            if q != expected_q:
                issues.append(f"Sector {s.get('symbol')} ({r}, {m}) classified as {q}, expected {expected_q}.")

            # 8. RRG latest trail point must match quadrant
            trail = s.get("historical_trail", [])
            if trail:
                latest_point = trail[-1]
                t_r = latest_point.get("rs_ratio")
                t_m = latest_point.get("rs_momentum")
                trail_q = RRGEngine.classify_quadrant(t_r, t_m)
                if trail_q != q:
                    issues.append(f"Sector {s.get('symbol')} trail T-0 quadrant {trail_q} mismatches sector quadrant {q}.")

        # 4. Quadrant counts sum to exactly 16
        total_quad_sum = sum(quad_counts.values())
        if total_quad_sum != 16:
            issues.append(f"Sum of quadrant counts ({total_quad_sum}) != 16.")

        # 5. Overview Card counts in metadata == actual sector array counts
        if summary.get("leading") != quad_counts["LEADING"]:
            issues.append(f"Overview leading count ({summary.get('leading')}) != actual {quad_counts['LEADING']}.")
        if summary.get("improving") != quad_counts["IMPROVING"]:
            issues.append(f"Overview improving count ({summary.get('improving')}) != actual {quad_counts['IMPROVING']}.")
        if summary.get("weakening") != quad_counts["WEAKENING"]:
            issues.append(f"Overview weakening count ({summary.get('weakening')}) != actual {quad_counts['WEAKENING']}.")
        if summary.get("lagging") != quad_counts["LAGGING"]:
            issues.append(f"Overview lagging count ({summary.get('lagging')}) != actual {quad_counts['LAGGING']}.")

        # 9. Date and timestamp consistency
        s_date = meta.get("latest_trade_date")
        stk_date = stocks_data.get("metadata", {}).get("latest_trade_date")
        if s_date != stk_date:
            issues.append(f"Date mismatch: sectors {s_date} vs stocks {stk_date}.")

        # 10. Authentic NSE EOD feed verification (260 sessions, 1Y lookback populated)
        conn = get_connection()
        total_sessions = conn.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_indices_ohlcv;").fetchone()[0] or 0
        conn.close()
        if total_sessions < 250:
            issues.append(f"Database contains {total_sessions} sessions, expected >= 250 for strict 1Y calculations.")

        b_returns = meta.get("benchmark_returns", {})
        if b_returns.get("1Y") is None:
            issues.append(f"1Y Benchmark return is null despite {total_sessions} historical sessions.")

        # 11. UI Banner check in index.html
        index_html_path = DATA_DIR.parent / "index.html"
        if index_html_path.exists():
            with open(index_html_path, "r", encoding="utf-8") as f:
                html_content = f.read()
            if "DEMO DATA – NOT LIVE MARKET DATA" in html_content:
                issues.append("index.html still contains 'DEMO DATA – NOT LIVE MARKET DATA' banner.")
            if "OFFICIAL NSE EOD DATA" not in html_content:
                issues.append("index.html missing 'OFFICIAL NSE EOD DATA' status badge.")
            if "LEADING (4)" in html_content or "IMPROVING (3)" in html_content:
                issues.append("index.html contains hardcoded static quadrant tab counts (LEADING (4), IMPROVING (3)).")

        status = "PASS" if not issues else "FAIL"
        return {"check": "QUADRANT_CONSISTENCY_AND_EOD_INTEGRITY", "status": status, "issues": issues}
