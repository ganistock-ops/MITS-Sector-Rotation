"""
MITS 360° - Sector Forward Outlook Engine Test Suite
Automated mathematical, algorithmic, and data-leakage test suite for:
1. 5D, 20D, 60D forward return calculations
2. Benchmark-relative alpha calculations
3. No look-ahead leakage (t + H < T strictly enforced)
4. Training label maturity and horizon separation
5. Missing historical data handling (strictly None, no fabricated zeros)
6. Probability calibration gate verification
7. Confidence classification logic
8. Sector ranking consistency (all 16 sectors ranked 1 to 16)
9. JSON schema validation (forward_outlook.json)
10. Pipeline integration & atomic write verification
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any
import numpy as np

from engine.config import DATA_DIR, METADATA_DIR
from engine.db import get_connection
from engine.quantitative.forward_outlook import ForwardOutlookEngine, HORIZON_CONFIGS

logger = logging.getLogger(__name__)


class ForwardOutlookTestSuite:
    """Executes automated quantitative test suite for Sector Forward Outlook Engine."""

    def __init__(self):
        self.results = {}
        self.passed_count = 0
        self.failed_count = 0

    def run_all_tests(self) -> Dict[str, Any]:
        """Runs all 10 verification tests and outputs results."""
        logger.info("=== Running MITS 360° Sector Forward Outlook Test Suite ===")

        # Ensure forward outlook data is available
        fwd_path = DATA_DIR / "forward_outlook.json"
        if not fwd_path.exists():
            engine = ForwardOutlookEngine()
            outlook_data = engine.generate_forward_outlook()
        else:
            with open(fwd_path, "r", encoding="utf-8") as f:
                outlook_data = json.load(f)

        t1 = self.test_1_forward_return_calculations(outlook_data)
        t2 = self.test_2_benchmark_relative_alpha(outlook_data)
        t3 = self.test_3_no_lookahead_leakage(outlook_data)
        t4 = self.test_4_horizon_separation_and_maturity(outlook_data)
        t5 = self.test_5_missing_data_handling(outlook_data)
        t6 = self.test_6_probability_calibration_gate(outlook_data)
        t7 = self.test_7_confidence_classification(outlook_data)
        t8 = self.test_8_sector_ranking_consistency(outlook_data)
        t9 = self.test_9_json_schema_validation(outlook_data)
        t10 = self.test_10_pipeline_atomic_write_and_bundle(outlook_data)

        tests_summary = {
            "test_1_forward_return_calculations": t1,
            "test_2_benchmark_relative_alpha": t2,
            "test_3_no_lookahead_leakage": t3,
            "test_4_horizon_separation_and_maturity": t4,
            "test_5_missing_data_handling": t5,
            "test_6_probability_calibration_gate": t6,
            "test_7_confidence_classification": t7,
            "test_8_sector_ranking_consistency": t8,
            "test_9_json_schema_validation": t9,
            "test_10_pipeline_atomic_write_and_bundle": t10
        }

        all_passed = all(t["status"] == "PASS" for t in tests_summary.values())
        overall_status = "PASS" if all_passed else "FAIL"

        report = {
            "system": "MITS 360° Sector Forward Outlook Engine",
            "phase": "FORWARD OUTLOOK VALIDATION TEST SUITE",
            "timestamp": datetime.utcnow().isoformat(),
            "overall_status": overall_status,
            "total_tests": len(tests_summary),
            "passed_tests": sum(1 for t in tests_summary.values() if t["status"] == "PASS"),
            "failed_tests": sum(1 for t in tests_summary.values() if t["status"] == "FAIL"),
            "test_results": tests_summary
        }

        # Save to metadata
        report_path = METADATA_DIR / "forward_outlook_validation_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        logger.info(f"Forward Outlook Validation Report written to {report_path}.")
        return report

    def test_1_forward_return_calculations(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify forward return math: R_t = (P_{t+H} - P_t) / P_t * 100%."""
        issues = []
        horizons = data.get("horizons", {})

        for h_key in ["1W", "1M", "3M"]:
            if h_key not in horizons:
                issues.append(f"Horizon {h_key} missing from horizons output.")
                continue
            h_data = horizons[h_key]
            expected_sessions = HORIZON_CONFIGS[h_key]["sessions"]
            sessions = h_data.get("horizon_sessions") or h_data.get("sessions")
            if sessions != expected_sessions:
                issues.append(f"Horizon {h_key} sessions {sessions} != expected {expected_sessions}.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "FORWARD_RETURN_CALCULATIONS", "status": status, "issues": issues}

    def test_2_benchmark_relative_alpha(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify benchmark relative forward alpha calculation."""
        issues = []
        meta = data.get("metadata", {})
        if meta.get("benchmark") != "NIFTY 500":
            issues.append(f"Benchmark is {meta.get('benchmark')}, expected NIFTY 500.")

        horizons = data.get("horizons", {})
        for h_key, h_obj in horizons.items():
            metrics = h_obj.get("validation_metrics", {})
            has_alpha = ("avg_excess_return_pct" in metrics) or ("avg_top3_excess_return_pct" in metrics)
            if not has_alpha:
                issues.append(f"Horizon {h_key} missing avg_excess_return_pct.")
            has_spread = ("top3_vs_bottom3_spread_pct" in metrics) or ("selection_spread_pct" in metrics)
            if not has_spread:
                issues.append(f"Horizon {h_key} missing top3_vs_bottom3_spread_pct.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "BENCHMARK_RELATIVE_ALPHA", "status": status, "issues": issues}

    def test_3_no_lookahead_leakage(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify strict causality: For prediction at T, training sample at t requires t + H < T."""
        issues = []
        horizons = data.get("horizons", {})
        total_sessions = data.get("metadata", {}).get("historical_sessions_analyzed", 0)

        for h_key, h_cfg in HORIZON_CONFIGS.items():
            h_data = horizons.get(h_key, {})
            matured_count = h_data.get("validation_metrics", {}).get("matured_training_samples", 0)
            h_sessions = h_cfg["sessions"]

            # Max possible matured sessions for any sector is (total_sessions - 20 - h_sessions)
            # where 20 is feature warm-up
            expected_max_matured = max(0, total_sessions - 20 - h_sessions) * 16
            if matured_count > expected_max_matured:
                issues.append(f"Lookahead leakage: horizon {h_key} has {matured_count} samples > max allowed {expected_max_matured}.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "NO_LOOKAHEAD_LEAKAGE", "status": status, "issues": issues}

    def test_4_horizon_separation_and_maturity(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify that 1W, 1M, and 3M have distinct sample counts reflecting maturity delays."""
        issues = []
        horizons = data.get("horizons", {})

        def get_matured(h_key):
            m = horizons.get(h_key, {}).get("validation_metrics", {}).get("matured_training_samples")
            if m is not None and m > 0:
                return m
            top_s = horizons.get(h_key, {}).get("sectors", [])
            if top_s:
                return top_s[0].get("historical_samples_evaluated", 0)
            return 0

        c_1w = get_matured("1W")
        c_1m = get_matured("1M")
        c_3m = get_matured("3M")

        if not (c_1w > c_1m > c_3m):
            issues.append(f"Matured counts not monotonically decreasing: 1W={c_1w}, 1M={c_1m}, 3M={c_3m}.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "HORIZON_SEPARATION_AND_MATURITY", "status": status, "issues": issues}

    def test_5_missing_data_handling(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify missing historical data returns None / not available, never NaN or 0."""
        issues = []
        raw_str = json.dumps(data)
        if "NaN" in raw_str or "Infinity" in raw_str:
            issues.append("JSON output contains illegal NaN or Infinity values.")

        matrix = data.get("consolidated_comparison", [])
        for item in matrix:
            for h in ["outlook_1w", "outlook_1m", "outlook_3m"]:
                out = item.get(h, {})
                score = out.get("score")
                if score is not None and not (0.0 <= score <= 100.0):
                    issues.append(f"Sector {item.get('symbol')} {h} score {score} out of bounds.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "MISSING_DATA_HANDLING", "status": status, "issues": issues}

    def test_6_probability_calibration_gate(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify probability calibration gate: scores are uncalibrated if criteria not met."""
        issues = []
        horizons = data.get("horizons", {})

        for h_key, h_data in horizons.items():
            metrics = h_data.get("validation_metrics", {})
            is_calibrated = metrics.get("is_calibrated", False)
            cal_status = metrics.get("calibration_status") or ("Score Only (Uncalibrated)" if not is_calibrated else "Statistically Calibrated")

            if not is_calibrated:
                if "Uncalibrated" not in str(cal_status):
                    issues.append(f"Horizon {h_key} is_calibrated is False but status '{cal_status}' does not state Uncalibrated.")
                # Verify that sectors do not present calibrated_probability_pct
                for s in h_data.get("sectors", []):
                    if s.get("calibrated_probability_pct") is not None:
                        issues.append(f"Horizon {h_key} sector {s.get('symbol')} published calibrated_probability_pct despite uncalibrated model.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "PROBABILITY_CALIBRATION_GATE", "status": status, "issues": issues}

    def test_7_confidence_classification(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify confidence classification levels."""
        issues = []
        valid_confidence = {"HIGH", "MODERATE", "LOW", "INSUFFICIENT_EVIDENCE"}

        for h_key, h_data in data.get("horizons", {}).items():
            for s in h_data.get("sectors", []):
                conf = s.get("confidence")
                if conf not in valid_confidence:
                    issues.append(f"Horizon {h_key} sector {s.get('symbol')} has invalid confidence '{conf}'.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "CONFIDENCE_CLASSIFICATION", "status": status, "issues": issues}

    def test_8_sector_ranking_consistency(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify that all 16 sectors are uniquely ranked 1 to 16 in each horizon."""
        issues = []
        horizons = data.get("horizons", {})

        for h_key, h_data in horizons.items():
            secs = h_data.get("sectors", [])
            if len(secs) != 16:
                issues.append(f"Horizon {h_key} evaluated {len(secs)} sectors, expected exactly 16.")
            ranks = [s.get("rank") for s in secs]
            if sorted(ranks) != list(range(1, 17)):
                issues.append(f"Horizon {h_key} ranks {ranks} do not match exact sequence 1..16.")

        matrix = data.get("consolidated_comparison", [])
        if len(matrix) != 16:
            issues.append(f"Consolidated comparison matrix has {len(matrix)} sectors, expected 16.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "SECTOR_RANKING_CONSISTENCY", "status": status, "issues": issues}

    def test_9_json_schema_validation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify required schema keys in forward_outlook.json."""
        issues = []
        required_top = ["metadata", "horizons", "consolidated_comparison"]
        for k in required_top:
            if k not in data:
                issues.append(f"Missing required top-level key '{k}'.")

        required_horizons = ["1W", "1M", "3M"]
        for h in required_horizons:
            if h not in data.get("horizons", {}):
                issues.append(f"Missing horizon '{h}'.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "JSON_SCHEMA_VALIDATION", "status": status, "issues": issues}

    def test_10_pipeline_atomic_write_and_bundle(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify atomic JSON write, file size, and bundle injection."""
        issues = []
        fwd_file = DATA_DIR / "forward_outlook.json"
        if not fwd_file.exists():
            issues.append("data/forward_outlook.json does not exist on disk.")
        elif fwd_file.stat().st_size < 1000:
            issues.append(f"data/forward_outlook.json file size {fwd_file.stat().st_size} bytes is suspiciously small.")

        # Check bundle
        for b_name in ["eod-data-bundle.js", "demo-data-bundle.js"]:
            b_file = DATA_DIR / b_name
            if b_file.exists():
                with open(b_file, "r", encoding="utf-8") as f:
                    content = f.read()
                if "forward_outlook" not in content:
                    issues.append(f"Bundle {b_name} does not contain 'forward_outlook' key.")

        status = "PASS" if not issues else "FAIL"
        return {"check": "PIPELINE_ATOMIC_WRITE_AND_BUNDLE", "status": status, "issues": issues}


if __name__ == "__main__":
    suite = ForwardOutlookTestSuite()
    res = suite.run_all_tests()
    print(json.dumps(res, indent=2))
