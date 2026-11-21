"""
MITS 360° - Data Quality & Validation Engine
Comprehensive multi-factor automated audits across universe consistency,
OHLC logical constraints, volume validity, duplicate records, and sector mapping integrity.
"""

import json
import logging
from datetime import datetime
from typing import Dict, List, Any
import pandas as pd

from engine.config import METADATA_DIR
from engine.db import get_connection, log_data_quality

logger = logging.getLogger(__name__)


class DataValidator:
    """Executes automated quality control checks across the entire financial data repository."""

    def __init__(self):
        self.anomalies: List[Dict[str, Any]] = []

    def check_ohlc_logical_constraints(self) -> Dict[str, Any]:
        """
        Validates OHLC invariants:
        - High >= Low
        - High >= Open
        - High >= Close
        - Low <= Open
        - Low <= Close
        - Open > 0, High > 0, Low > 0, Close > 0
        """
        conn = get_connection()
        cursor = conn.cursor()

        # Find rows violating invariants
        cursor.execute("""
            SELECT symbol, trade_date, open, high, low, close
            FROM daily_ohlcv
            WHERE high < low
               OR high < open
               OR high < close
               OR low > open
               OR low > close
               OR open <= 0
               OR close <= 0;
        """)
        bad_rows = cursor.fetchall()
        conn.close()

        violations = []
        for r in bad_rows:
            violations.append({
                "symbol": r[0],
                "trade_date": r[1],
                "open": r[2],
                "high": r[3],
                "low": r[4],
                "close": r[5],
                "issue": "OHLC Invariant Violation (High < Low/Open/Close or Low > Open/Close or <= 0)"
            })

        status = "PASS" if len(violations) == 0 else "FAIL"
        log_data_quality(
            trade_date=None,
            check_type="OHLC_LOGICAL_INVARIANTS",
            status=status,
            anomalies_count=len(violations),
            details=f"Violations count: {len(violations)}"
        )

        return {
            "check": "OHLC_LOGICAL_INVARIANTS",
            "status": status,
            "violations_count": len(violations),
            "samples": violations[:10]
        }

    def check_duplicate_records(self) -> Dict[str, Any]:
        """Checks for duplicate (symbol, trade_date) pairs in daily_ohlcv."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT symbol, trade_date, COUNT(*)
            FROM daily_ohlcv
            GROUP BY symbol, trade_date
            HAVING COUNT(*) > 1;
        """)
        duplicates = cursor.fetchall()
        conn.close()

        count = len(duplicates)
        status = "PASS" if count == 0 else "FAIL"
        log_data_quality(
            trade_date=None,
            check_type="DUPLICATE_RECORDS",
            status=status,
            anomalies_count=count,
            details=f"Duplicate symbol-date pairs: {count}"
        )

        return {
            "check": "DUPLICATE_RECORDS",
            "status": status,
            "duplicate_count": count,
            "samples": [{"symbol": r[0], "trade_date": r[1], "count": r[2]} for r in duplicates[:5]]
        }

    def check_zero_or_negative_volume(self) -> Dict[str, Any]:
        """Checks for zero or negative trading volume on active Nifty 500 equities."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT o.symbol, o.trade_date, o.volume
            FROM daily_ohlcv o
            JOIN stocks_universe u ON o.symbol = u.symbol
            WHERE u.is_nifty500 = 1 AND o.volume <= 0;
        """)
        rows = cursor.fetchall()
        conn.close()

        count = len(rows)
        # In highly liquid Nifty 500, volume should virtually never be 0 on open trading days
        status = "PASS" if count == 0 else "WARNING"
        log_data_quality(
            trade_date=None,
            check_type="ZERO_OR_NEGATIVE_VOLUME",
            status=status,
            anomalies_count=count,
            details=f"Nifty 500 zero volume occurrences: {count}"
        )

        return {
            "check": "ZERO_OR_NEGATIVE_VOLUME",
            "status": status,
            "zero_volume_count": count,
            "samples": [{"symbol": r[0], "trade_date": r[1], "volume": r[2]} for r in rows[:5]]
        }

    def check_universe_coverage_and_count(self) -> Dict[str, Any]:
        """Validates that the Nifty 500 universe has the expected ~500 constituent count and valid symbols."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM stocks_universe WHERE is_nifty500 = 1 AND status = 'ACTIVE';")
        active_count = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM stocks_universe WHERE symbol IS NULL OR TRIM(symbol) = '';")
        blank_symbols = cursor.fetchone()[0] or 0
        conn.close()

        # Expected range: 495 to 505
        is_count_valid = 495 <= active_count <= 505
        status = "PASS" if (is_count_valid and blank_symbols == 0) else "WARNING"

        log_data_quality(
            trade_date=None,
            check_type="UNIVERSE_CONSTITUENT_COUNT",
            status=status,
            anomalies_count=0 if is_count_valid else 1,
            details=f"Active Nifty 500 count: {active_count}, Blank symbols: {blank_symbols}"
        )

        return {
            "check": "UNIVERSE_CONSTITUENT_COUNT",
            "status": status,
            "active_nifty500_count": active_count,
            "expected_count": 500,
            "blank_symbols_count": blank_symbols
        }

    def check_sector_classification_coverage(self) -> Dict[str, Any]:
        """Validates sector mapping completeness and counts unclassified/unverified stocks."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT COUNT(*)
            FROM stocks_universe
            WHERE is_nifty500 = 1 AND (sector_id = 'UNCLASSIFIED' OR is_verified = 0);
        """)
        unverified_count = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM stocks_universe WHERE is_nifty500 = 1;")
        total_500 = cursor.fetchone()[0] or 1

        conn.close()

        coverage_pct = round(((total_500 - unverified_count) / total_500) * 100, 2)
        status = "PASS" if coverage_pct >= 95.0 else "WARNING"

        log_data_quality(
            trade_date=None,
            check_type="SECTOR_CLASSIFICATION_COVERAGE",
            status=status,
            anomalies_count=unverified_count,
            details=f"Verified coverage: {coverage_pct}%, Unverified count: {unverified_count}"
        )

        return {
            "check": "SECTOR_CLASSIFICATION_COVERAGE",
            "status": status,
            "coverage_percentage": coverage_pct,
            "unverified_stocks_count": unverified_count,
            "total_constituents": total_500
        }

    def check_indices_benchmark_integrity(self) -> Dict[str, Any]:
        """Validates that official Sectoral Indices and NIFTY 500 benchmark have continuous records."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(DISTINCT index_symbol) FROM daily_indices_ohlcv;")
        index_count = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM daily_indices_ohlcv WHERE index_symbol = 'NIFTY 500';")
        nifty500_records = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM daily_indices_ohlcv WHERE close <= 0;")
        invalid_index_prices = cursor.fetchone()[0] or 0

        conn.close()

        # We expect at least 16 sectoral indices + NIFTY 500 (17+ indices)
        status = "PASS" if (index_count >= 16 and nifty500_records > 0 and invalid_index_prices == 0) else "NEEDS_ATTENTION"

        log_data_quality(
            trade_date=None,
            check_type="INDICES_BENCHMARK_INTEGRITY",
            status=status,
            anomalies_count=invalid_index_prices,
            details=f"Tracked indices: {index_count}, Nifty 500 sessions: {nifty500_records}, Invalid closes: {invalid_index_prices}"
        )

        return {
            "check": "INDICES_BENCHMARK_INTEGRITY",
            "status": status,
            "total_indices_tracked": index_count,
            "nifty500_benchmark_sessions": nifty500_records,
            "invalid_price_records": invalid_index_prices
        }

    def run_all_audits(self) -> Dict[str, Any]:
        """Runs all validation audits and writes a structured report to data/metadata/data_quality_report.json."""
        logger.info("Executing comprehensive financial data quality audits...")

        c1 = self.check_ohlc_logical_constraints()
        c2 = self.check_duplicate_records()
        c3 = self.check_zero_or_negative_volume()
        c4 = self.check_universe_coverage_and_count()
        c5 = self.check_sector_classification_coverage()
        c6 = self.check_indices_benchmark_integrity()

        overall_status = "PASS"
        if any(c["status"] == "FAIL" for c in [c1, c2, c3, c4, c5, c6]):
            overall_status = "FAIL"
        elif any(c["status"] in ["WARNING", "NEEDS_ATTENTION"] for c in [c1, c2, c3, c4, c5, c6]):
            overall_status = "NEEDS ATTENTION"

        report = {
            "overall_status": overall_status,
            "timestamp": datetime.utcnow().isoformat(),
            "audit_summary": {
                "ohlc_integrity": c1["status"],
                "duplicate_records": c2["status"],
                "volume_integrity": c3["status"],
                "universe_count_integrity": c4["status"],
                "sector_mapping_integrity": c5["status"],
                "indices_benchmark_integrity": c6["status"]
            },
            "detailed_checks": {
                "ohlc_constraints": c1,
                "duplicates": c2,
                "volume": c3,
                "universe_count": c4,
                "sector_classification": c5,
                "indices_benchmark": c6
            }
        }

        # Write quality report
        out_path = METADATA_DIR / "data_quality_report.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        logger.info(f"Data Quality Report completed with overall status: {overall_status}")
        return report
