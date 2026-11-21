"""
MITS 360° - Data Pipeline Master Orchestrator
Coordinates universe synchronization, Bhavcopy downloads, historical backfilling,
data quality audits, and frontend JSON exports into a unified, reliable workflow.
"""

import logging
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional

from engine.db import init_database
from engine.universe_engine import UniverseEngine
from engine.bhavcopy_downloader import BhavcopyDownloader
from engine.index_downloader import IndexDownloader
from engine.historical_engine import HistoricalEngine
from engine.validator import DataValidator
from engine.exporter import FrontendExporter

logger = logging.getLogger(__name__)


class DataPipeline:
    """Master workflow orchestrator for MITS 360° EOD data collection and foundation engine."""

    def __init__(self):
        init_database()
        self.universe_engine = UniverseEngine()
        self.bhavcopy_downloader = BhavcopyDownloader()
        self.index_downloader = IndexDownloader()
        self.historical_engine = HistoricalEngine()
        self.validator = DataValidator()
        self.exporter = FrontendExporter()

    def run_daily_update(self, target_date: Optional[date] = None, force: bool = False) -> Dict[str, Any]:
        """
        Executes standard daily EOD update:
        1. Syncs Nifty 500 universe & sector mapping.
        2. Downloads Bhavcopy for target_date (or latest trading day).
        3. Validates records.
        4. Exports frontend JSON data feeds.
        """
        logger.info("=== Starting MITS 360° Daily EOD Data Update Workflow ===")
        start_time = datetime.utcnow()

        # Step 1: Universe Sync
        logger.info("[Step 1/4] Synchronizing Nifty 500 universe and sector classifications...")
        universe_result = self.universe_engine.run()

        # Step 2: Bhavcopy Download
        if target_date is None:
            # Default to today if weekday, or previous weekday
            today = date.today()
            if today.weekday() == 5:  # Saturday -> Friday
                target_date = today - timedelta(days=1)
            elif today.weekday() == 6:  # Sunday -> Friday
                target_date = today - timedelta(days=2)
            else:
                target_date = today

        logger.info(f"[Step 2/4] Downloading and parsing Bhavcopy & Index data for {target_date}...")
        bhav_result = self.bhavcopy_downloader.download_and_process_date(target_date, force=force)
        self.index_downloader.download_and_process_date(target_date)

        # If today is not yet available, try the previous trading day
        if not bhav_result:
            logger.info(f"Bhavcopy for {target_date} not yet available. Checking previous trading day...")
            prev_day = target_date - timedelta(days=1)
            while prev_day.weekday() >= 5:
                prev_day -= timedelta(days=1)
            bhav_result = self.bhavcopy_downloader.download_and_process_date(prev_day, force=force)
            self.index_downloader.download_and_process_date(prev_day)
            if bhav_result:
                target_date = prev_day

        # Step 3: Run Validation Audits
        logger.info("[Step 3/4] Running automated financial data quality audits...")
        validation_report = self.validator.run_all_audits()

        # Step 4: Export JSON data feeds
        logger.info("[Step 4/4] Generating standardized JSON feeds for dashboard integration...")
        export_summary = self.exporter.run_all_exports()

        duration = (datetime.utcnow() - start_time).total_seconds()
        logger.info(f"=== MITS 360° Daily EOD Workflow Completed in {duration:.2f}s ===")

        return {
            "workflow": "DAILY_EOD_UPDATE",
            "execution_time_seconds": round(duration, 2),
            "target_date": str(target_date),
            "universe_summary": universe_result,
            "bhavcopy_summary": bhav_result,
            "validation_report": validation_report,
            "export_summary": export_summary
        }

    def run_backfill(self, days_back: int = 15, end_date: Optional[date] = None, force: bool = False) -> Dict[str, Any]:
        """
        Executes a historical backfill workflow over a date range:
        1. Syncs Nifty 500 universe & sector mapping.
        2. Backfills Bhavcopy across days_back.
        3. Runs validation audits.
        4. Exports frontend JSON data feeds.
        """
        logger.info(f"=== Starting MITS 360° Historical Backfill Workflow ({days_back} days) ===")
        start_time = datetime.utcnow()

        # Step 1: Universe Sync
        logger.info("[Step 1/4] Synchronizing Nifty 500 universe...")
        universe_result = self.universe_engine.run()

        # Step 2: Historical Backfill
        logger.info(f"[Step 2/4] Executing historical backfill for {days_back} days...")
        backfill_result = self.historical_engine.backfill(days_back=days_back, end_date=end_date, force=force)

        # Step 3: Validation
        logger.info("[Step 3/4] Running data quality validation...")
        validation_report = self.validator.run_all_audits()

        # Step 4: Exports
        logger.info("[Step 4/4] Exporting frontend feeds...")
        export_summary = self.exporter.run_all_exports()

        duration = (datetime.utcnow() - start_time).total_seconds()
        logger.info(f"=== Historical Backfill Workflow Completed in {duration:.2f}s ===")

        return {
            "workflow": "HISTORICAL_BACKFILL",
            "execution_time_seconds": round(duration, 2),
            "universe_summary": universe_result,
            "backfill_summary": backfill_result,
            "validation_report": validation_report,
            "export_summary": export_summary
        }
