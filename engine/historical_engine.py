"""
MITS 360° - Historical Data Engine & Backfill Mechanism
Maintains chronological daily equity records, supports historical backfilling,
incremental daily catch-ups, and computes data completeness statistics.
"""

import logging
import json
import time
from datetime import datetime, date, timedelta
from typing import Dict, List, Any, Optional
import pandas as pd

from engine.config import METADATA_DIR, PROCESSED_STOCKS_DIR
from engine.db import get_connection
from engine.bhavcopy_downloader import BhavcopyDownloader
from engine.index_downloader import IndexDownloader

logger = logging.getLogger(__name__)


class HistoricalEngine:
    """Manages historical backfills, incremental daily catch-up, and continuity analysis."""

    def __init__(self):
        self.downloader = BhavcopyDownloader()
        self.index_downloader = IndexDownloader()

    def get_latest_stored_date(self) -> Optional[date]:
        """Returns the most recent trade date currently stored in daily_ohlcv."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(trade_date) FROM daily_ohlcv;")
        row = cursor.fetchone()
        conn.close()

        if row and row[0]:
            return datetime.strptime(row[0], "%Y-%m-%d").date()
        return None

    def get_stored_dates(self) -> List[date]:
        """Returns sorted list of all trade dates currently stored in daily_ohlcv."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT trade_date FROM daily_ohlcv ORDER BY trade_date ASC;")
        rows = cursor.fetchall()
        conn.close()
        return [datetime.strptime(r[0], "%Y-%m-%d").date() for r in rows if r[0]]

    def backfill(self, days_back: int = 30, end_date: Optional[date] = None, force: bool = False) -> Dict[str, Any]:
        """
        Backfills historical EOD Bhavcopies for the specified number of calendar days.
        """
        if end_date is None:
            end_date = date.today()

        start_date = end_date - timedelta(days=days_back)
        logger.info(f"Starting historical backfill from {start_date} to {end_date} ({days_back} days)...")

        results = {
            "requested_days": days_back,
            "start_date": start_date.strftime("%Y-%m-%d"),
            "end_date": end_date.strftime("%Y-%m-%d"),
            "downloaded_dates": [],
            "skipped_dates": [],
            "failed_or_holiday_dates": [],
            "total_records_added": 0
        }

        current = start_date
        while current <= end_date:
            # Skip weekends
            if current.weekday() >= 5:
                current += timedelta(days=1)
                continue

            date_str = current.strftime("%Y-%m-%d")

            # Check if already present
            stock_cached = not force and self.downloader.is_date_already_downloaded(current)
            index_cached = not force and self.index_downloader.is_date_already_downloaded(current)

            if stock_cached and index_cached:
                results["skipped_dates"].append(date_str)
                current += timedelta(days=1)
                continue

            try:
                res = None
                if not stock_cached:
                    res = self.downloader.download_and_process_date(current, force=force)
                if not index_cached:
                    self.index_downloader.download_and_process_date(current)

                if res and res.get("equity_records", 0) > 0:
                    results["downloaded_dates"].append(date_str)
                    results["total_records_added"] += res.get("stored_count", 0)
                elif stock_cached:
                    results["skipped_dates"].append(date_str)
                else:
                    results["failed_or_holiday_dates"].append(date_str)
            except Exception as e:
                logger.error(f"Error backfilling {date_str}: {e}")
                results["failed_or_holiday_dates"].append(date_str)

            # Politeness throttle
            time.sleep(0.08)
            current += timedelta(days=1)

        # Re-compute completeness statistics
        self.compute_completeness_statistics()

        logger.info(f"Backfill finished: {len(results['downloaded_dates'])} dates downloaded, {len(results['skipped_dates'])} skipped, {len(results['failed_or_holiday_dates'])} holidays/missing.")
        return results

    def incremental_update(self) -> Dict[str, Any]:
        """
        Performs incremental catch-up by identifying missing trading dates
        between the latest stored date and today.
        """
        latest_date = self.get_latest_stored_date()
        today = date.today()

        if not latest_date:
            logger.info("No prior data found in database. Initiating 30-day baseline backfill...")
            return self.backfill(days_back=30, end_date=today)

        if latest_date >= today:
            logger.info(f"Database is already up to date as of {latest_date}.")
            return {"status": "UP_TO_DATE", "latest_date": str(latest_date), "dates_downloaded": []}

        days_gap = (today - latest_date).days
        logger.info(f"Incremental catch-up needed: latest stored date is {latest_date}, gap is {days_gap} days.")
        return self.backfill(days_back=days_gap + 1, end_date=today)

    def compute_completeness_statistics(self) -> Dict[str, Any]:
        """
        Computes completeness, session counts, and Nifty 500 coverage metrics.
        Saves report to data/metadata/historical_completeness.json.
        """
        conn = get_connection()
        cursor = conn.cursor()

        # Total sessions
        cursor.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_ohlcv;")
        total_sessions = cursor.fetchone()[0] or 0

        # Date range
        cursor.execute("SELECT MIN(trade_date), MAX(trade_date) FROM daily_ohlcv;")
        min_date, max_date = cursor.fetchone()

        # Total records
        cursor.execute("SELECT COUNT(*) FROM daily_ohlcv;")
        total_records = cursor.fetchone()[0] or 0

        # Average records per session
        avg_records = round(total_records / total_sessions, 1) if total_sessions > 0 else 0

        # Nifty 500 coverage
        cursor.execute("""
            SELECT o.trade_date, COUNT(DISTINCT o.symbol)
            FROM daily_ohlcv o
            JOIN stocks_universe u ON o.symbol = u.symbol
            WHERE u.is_nifty500 = 1
            GROUP BY o.trade_date
            ORDER BY o.trade_date DESC
            LIMIT 10;
        """)
        recent_nifty500_coverage = [
            {"date": r[0], "nifty500_symbols_present": r[1], "pct_coverage": round((r[1] / 500) * 100, 1)}
            for r in cursor.fetchall()
        ]

        # Official Indices sessions count
        cursor.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_indices_ohlcv;")
        index_sessions = cursor.fetchone()[0] or 0

        conn.close()

        # Quantitative Horizon Sufficiency Assessment
        sufficiency = {
            "1W_horizon": {
                "required_sessions": 5,
                "available_sessions": total_sessions,
                "status": "PASS" if total_sessions >= 5 else "FAIL",
                "notes": "Sufficient for 1-Week relative returns & short-term momentum"
            },
            "1M_horizon": {
                "required_sessions": 21,
                "available_sessions": total_sessions,
                "status": "PASS" if total_sessions >= 21 else "NEEDS_ATTENTION",
                "notes": "Requires ~21 trading sessions for 1-Month rolling return"
            },
            "3M_horizon": {
                "required_sessions": 63,
                "available_sessions": total_sessions,
                "status": "PASS" if total_sessions >= 63 else "NEEDS_ATTENTION",
                "notes": "Requires ~63 trading sessions for quarterly rotation"
            },
            "6M_horizon": {
                "required_sessions": 125,
                "available_sessions": total_sessions,
                "status": "PASS" if total_sessions >= 125 else "NEEDS_ATTENTION",
                "notes": "Requires ~125 trading sessions for semi-annual rotation"
            },
            "1Y_horizon": {
                "required_sessions": 250,
                "available_sessions": total_sessions,
                "status": "PASS" if total_sessions >= 250 else "INSUFFICIENT_SAMPLES",
                "notes": f"Requires strictly 250 trading sessions (Available: {total_sessions} sessions)"
            },
            "RRG_coordinates": {
                "required_sessions": 28,  # Minimum 14-period RS-Ratio + 14-period RS-Momentum
                "available_sessions": total_sessions,
                "status": "PASS" if total_sessions >= 28 else "NEEDS_ATTENTION",
                "notes": "Minimum required for initial JdK RS-Ratio & RS-Momentum calculation"
            }
        }

        stats = {
            "total_trading_sessions": total_sessions,
            "total_index_sessions": index_sessions,
            "earliest_date": min_date,
            "latest_date": max_date,
            "total_ohlcv_records": total_records,
            "average_records_per_session": avg_records,
            "recent_session_coverage": recent_nifty500_coverage,
            "horizon_sufficiency": sufficiency,
            "last_computed_at": datetime.utcnow().isoformat()
        }

        # Save to metadata
        out_path = METADATA_DIR / "historical_completeness.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)

        return stats
