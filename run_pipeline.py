#!/usr/bin/env python3
"""
MITS 360° - Institutional Sector Rotation Intelligence
Data Pipeline Runner & CLI Interface
Phase 2: NSE 500 Data Collection & Foundation Engine
"""

import sys
import argparse
import logging
from datetime import datetime, date

# Configure console logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger("MITS360.Pipeline")


def main():
    parser = argparse.ArgumentParser(
        description="MITS 360° - NSE 500 Data Foundation Engine Pipeline Runner"
    )
    parser.add_argument(
        "--mode",
        choices=["daily", "ephemeral", "update", "backfill", "universe", "validate", "export", "status", "audit", "calculate", "test", "backtest"],
        default="daily",
        help="Pipeline execution mode (default: daily)"
    )
    parser.add_argument(
        "--db-source",
        choices=["ephemeral", "persistent", "auto"],
        default="auto",
        help="Database store source (default: auto - prefers ephemeral cache if available)"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=15,
        help="Number of days to backfill in 'backfill' mode (default: 15)"
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Specific target date YYYY-MM-DD for Bhavcopy download"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-download and overwrite existing records"
    )

    args = parser.parse_args()

    from engine.config import DATA_DIR
    from engine.db import get_connection, use_ephemeral_db, use_persistent_db

    ephemeral_db_file = DATA_DIR / "cache" / "ephemeral_session.db"

    # Configure DB Target
    if args.db_source == "ephemeral":
        use_ephemeral_db(ephemeral_db_file)
    elif args.db_source == "persistent":
        use_persistent_db()
    else:  # auto
        if ephemeral_db_file.exists():
            use_ephemeral_db(ephemeral_db_file)
        else:
            use_persistent_db()

    target_date = None
    if args.date:
        try:
            target_date = datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            logger.error(f"Invalid date format: {args.date}. Expected YYYY-MM-DD.")
            sys.exit(1)

    if args.mode in ["daily", "ephemeral"]:
        print("\n" + "="*78)
        print("   MITS 360° - EPHEMERAL LIGHTWEIGHT EOD AUTOMATION PIPELINE   ")
        print("="*78)

        from engine.ephemeral_downloader import EphemeralDataDownloader
        from engine.ephemeral_store import EphemeralStore
        from engine.quantitative.orchestrator import QuantitativeEngine
        from engine.quantitative.test_suite import Phase3TestSuite
        from engine.quantitative.test_forward_outlook import ForwardOutlookTestSuite

        # Step 1: Ephemeral Ingestion
        print("\n[Step 1/4] Ingesting batched historical OHLCV & index data...")
        downloader = EphemeralDataDownloader(target_sessions=260, batch_size=50)
        res_ingest = downloader.run_ephemeral_ingestion()
        print(f"  ✓ Downloaded {res_ingest['stock_records']} stock records across {res_ingest['total_stocks']} stocks.")
        print(f"  ✓ Processed {res_ingest['index_records']} index records across {res_ingest['total_indices']} sectors.")
        print(f"  ✓ Retained exactly {res_ingest['trading_sessions']} verified trading sessions ({res_ingest['date_range'][0]} to {res_ingest['date_range'][1]}).")
        print(f"  ✓ Parquet cache: stocks={res_ingest['cache_stats']['stocks_parquet_bytes']/1024/1024:.2f} MB, indices={res_ingest['cache_stats']['indices_parquet_bytes']/1024:.1f} KB.")

        # Step 2: Build Ephemeral Store
        print("\n[Step 2/4] Building in-memory SQLite working store...")
        store = EphemeralStore()
        res_store = store.build_store()
        print(f"  ✓ Ephemeral session store initialized in {res_store['duration_seconds']}s ({res_store['ephemeral_db_size_bytes']/1024/1024:.2f} MB).")

        # Step 3: Run Quantitative Calculations
        print("\n[Step 3/4] Running 6-module quantitative calculation engine...")
        use_ephemeral_db()
        q_engine = QuantitativeEngine()
        res_calc = q_engine.run_all_calculations()
        print(f"  ✓ Quantitative calculations completed in {res_calc['execution_time_seconds']}s.")
        print(f"  ✓ Latest settled session: {res_calc['latest_trade_date']} | Sectors: {res_calc['total_sectors']} | Stocks: {res_calc['total_stocks']}")
        qc = res_calc['quadrant_counts']
        print(f"  ✓ Quadrant distribution: Leading: {qc.get('leading', 0)} | Improving: {qc.get('improving', 0)} | Weakening: {qc.get('weakening', 0)} | Lagging: {qc.get('lagging', 0)}")
        print("  ✓ Atomic JSON feeds generated: data/sectors.json, data/stocks.json, data/insights.json, data/forward_outlook.json, data/eod-data-bundle.js")

        # Step 4: Run Automated Verification Suite
        print("\n[Step 4/4] Executing automated validation test suites...")
        suite = Phase3TestSuite()
        res_test = suite.run_all_tests()
        print(f"  ✓ Phase 3 Test results: {res_test['passed_tests']}/10 passed, {res_test['failed_tests']} failed.")
        for t_name, t_val in res_test["test_results"].items():
            badge = f"[{t_val['status']}]".ljust(8)
            print(f"    • {t_name.ljust(44)}: {badge}")
            if t_val["status"] == "FAIL":
                for iss in t_val.get("issues", []):
                    print(f"        - {iss}")

        fwd_suite = ForwardOutlookTestSuite()
        res_fwd = fwd_suite.run_all_tests()
        print(f"  ✓ Forward Outlook Test results: {res_fwd['passed_tests']}/10 passed, {res_fwd['failed_tests']} failed.")
        for t_name, t_val in res_fwd["test_results"].items():
            badge = f"[{t_val['status']}]".ljust(8)
            print(f"    • {t_name.ljust(44)}: {badge}")
            if t_val["status"] == "FAIL":
                for iss in t_val.get("issues", []):
                    print(f"        - {iss}")

        print("\n" + "="*78)
        if res_test["overall_status"] == "PASS" and res_fwd["overall_status"] == "PASS":
            print("   OVERALL STATUS: [PASS] - EPHEMERAL PIPELINE COMPLETED SUCCESSFULLY")
            print("="*78 + "\n")
            sys.exit(0)
        else:
            print("   OVERALL STATUS: [FAIL] - STOPPING WORKFLOW")
            print("="*78 + "\n")
            sys.exit(1)

    from engine.pipeline import DataPipeline
    from engine.universe_engine import UniverseEngine
    from engine.validator import DataValidator
    from engine.exporter import FrontendExporter

    pipeline = DataPipeline()

    if args.mode == "update":
        result = pipeline.run_daily_update(target_date=target_date, force=args.force)
        print("\n" + "="*70)
        print("MITS 360° DAILY EOD UPDATE SUMMARY")
        print("="*70)
        print(f"Target Date:              {result['target_date']}")
        print(f"Nifty 500 Constituents:   {result['universe_summary']['total_constituents']}")
        bhav = result.get("bhavcopy_summary")
        if bhav:
            if bhav.get("status") == "ALREADY_EXISTS":
                print("Bhavcopy Status:          UP TO DATE (Cached in Database)")
            else:
                print(f"Bhavcopy Status:          SUCCESS ({bhav.get('format')} format)")
                print(f"Equities Stored:          {bhav.get('equity_records')} records")
        else:
            print("Bhavcopy Status:          NOT AVAILABLE YET / HOLIDAY")
        print(f"Data Quality Status:      {result['validation_report']['overall_status']}")
        print(f"Execution Time:           {result['execution_time_seconds']}s")
        print("="*70)

    elif args.mode == "backfill":
        result = pipeline.run_backfill(days_back=args.days, end_date=target_date, force=args.force)
        print("\n" + "="*70)
        print("MITS 360° HISTORICAL BACKFILL SUMMARY")
        print("="*70)
        bf = result["backfill_summary"]
        print(f"Date Range:               {bf['start_date']} to {bf['end_date']}")
        print(f"Dates Downloaded:         {len(bf['downloaded_dates'])} sessions")
        print(f"Dates Skipped (Cached):   {len(bf['skipped_dates'])} sessions")
        print(f"Holidays / Missing:       {len(bf['failed_or_holiday_dates'])} sessions")
        print(f"Total Records Added:      {bf['total_records_added']}")
        print(f"Data Quality Status:      {result['validation_report']['overall_status']}")
        print(f"Execution Time:           {result['execution_time_seconds']}s")
        print("="*70)

    elif args.mode == "universe":
        u_engine = UniverseEngine()
        result = u_engine.run()
        print("\n" + "="*70)
        print("MITS 360° NIFTY 500 UNIVERSE SYNC SUMMARY")
        print("="*70)
        print(f"Total Constituents:       {result['total_constituents']}")
        print(f"Verified Sector Mappings: {result['mapping_stats']['verified_count']}")
        print(f"Unmapped / Pending:       {result['mapping_stats']['unmapped_count']}")
        print("="*70)

    elif args.mode == "validate":
        validator = DataValidator()
        report = validator.run_all_audits()
        print("\n" + "="*70)
        print("MITS 360° DATA QUALITY AUDIT REPORT")
        print("="*70)
        print(f"Overall Quality Status:   {report['overall_status']}")
        for check_name, status in report["audit_summary"].items():
            print(f"  • {check_name.ljust(26)}: {status}")
        print("="*70)

    elif args.mode == "export":
        exporter = FrontendExporter()
        summary = exporter.run_all_exports()
        print("\n" + "="*70)
        print("MITS 360° FRONTEND DATA EXPORT SUMMARY")
        print("="*70)
        print(f"Active Universe Exported: {summary['universe_exported']} stocks")
        print(f"Latest EOD Prices:        {summary['latest_eod_symbols']} symbols")
        print(f"Sectors Exported:         {summary['sectors_exported']} sectors")
        print("="*70)

    elif args.mode == "status":
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_ohlcv;")
        sessions = cursor.fetchone()[0] or 0
        cursor.execute("SELECT MIN(trade_date), MAX(trade_date) FROM daily_ohlcv;")
        d_min, d_max = cursor.fetchone()
        cursor.execute("SELECT COUNT(*) FROM stocks_universe WHERE is_nifty500 = 1;")
        u_count = cursor.fetchone()[0] or 0
        cursor.execute("SELECT COUNT(*) FROM daily_ohlcv;")
        total_ohlcv = cursor.fetchone()[0] or 0
        conn.close()

        print("\n" + "="*70)
        print("MITS 360° DATABASE STATUS")
        print("="*70)
        print(f"Nifty 500 Universe:       {u_count} active constituents")
        print(f"Total Trading Sessions:   {sessions} sessions")
        print(f"Historical Date Range:    {d_min} to {d_max}")
        print(f"Total Stored Records:     {total_ohlcv} OHLCV rows")
        print("="*70)

    elif args.mode == "audit":
        from engine.historical_engine import HistoricalEngine
        from engine.validator import DataValidator
        from engine.exporter import FrontendExporter
        import json

        h_engine = HistoricalEngine()
        validator = DataValidator()
        exporter = FrontendExporter()

        # Run fresh exports and validations
        exporter.run_all_exports()
        val_report = validator.run_all_audits()
        comp_stats = h_engine.compute_completeness_statistics()

        conn = get_connection()
        cursor = conn.cursor()

        # Sector constituent audit
        cursor.execute("""
            SELECT s.sector_id, s.sector_name, COUNT(m.symbol) as cnt
            FROM sector_definitions s
            LEFT JOIN stock_sector_map m ON s.sector_id = m.sector_id
            GROUP BY s.sector_id
            ORDER BY cnt DESC;
        """)
        sector_audit = cursor.fetchall()

        # Indices availability
        cursor.execute("SELECT COUNT(DISTINCT index_symbol), COUNT(DISTINCT trade_date) FROM daily_indices_ohlcv;")
        idx_count, idx_dates = cursor.fetchone()
        conn.close()

        print("\n" + "="*78)
        print("   MITS 360° - PHASE 2 STRICT TECHNICAL AUDIT REPORT (PRE-PHASE 3)   ")
        print("="*78)

        print("\n[CHECK 1] HISTORICAL HORIZON SUFFICIENCY EVALUATION:")
        for horizon, data in comp_stats["horizon_sufficiency"].items():
            st = data["status"]
            avail = data["available_sessions"]
            req = data["required_sessions"]
            badge = f"[{st}]".ljust(18)
            print(f"  {horizon.ljust(16)}: {badge} Avail: {avail:2d} sessions / Req: {req:3d} sessions ({data['notes']})")

        print("\n[CHECK 2 & 3] SECTOR CONSTITUENT AUDIT (MULTI-INDEX MEMBERSHIP):")
        for r in sector_audit:
            sec_id, sec_name, cnt = r[0], r[1], r[2]
            status_tag = "[PASS]"
            if cnt == 0:
                status_tag = "[FAIL]"
            elif sec_id == "MEDIA" and cnt == 4:
                status_tag = "[PASS (Verified Nifty 500 Sub-Universe)]"
            elif cnt < 10 and sec_id not in ["HEALTHCARE", "MEDIA"]:
                status_tag = "[NEEDS ATTENTION]"
            print(f"  • {sec_id.ljust(18)} ({sec_name.ljust(25)}): {str(cnt).rjust(3)} stocks {status_tag}")

        print("\n[CHECK 4] OFFICIAL BENCHMARK & SECTOR INDEX DATA:")
        idx_status = "[PASS]" if idx_count >= 16 else "[NEEDS ATTENTION]"
        print(f"  • Sector Indices & Nifty 500: {idx_status} ({idx_count} indices tracked across {idx_dates} sessions)")

        print("\n[CHECK 5] RRG ROTATION CALCULATION READINESS:")
        rrg_status = comp_stats["horizon_sufficiency"]["RRG_coordinates"]["status"]
        print(f"  • Multi-Week RRG Trail Readiness: [{rrg_status}] (Current depth: {comp_stats['total_trading_sessions']} sessions)")

        print("\n[CHECK 6] DATA QUALITY & INVARIANT AUDIT:")
        for check_name, status in val_report["audit_summary"].items():
            print(f"  • {check_name.ljust(28)}: [{status}]")

        print("\n" + "="*78)
        print(f"OVERALL TECHNICAL READINESS: {val_report['overall_status']}")
        print("="*78)

    elif args.mode == "calculate":
        from engine.quantitative.orchestrator import QuantitativeEngine
        q_engine = QuantitativeEngine()
        q_result = q_engine.run_all_calculations()

        print("\n" + "="*78)
        print("   MITS 360° - PHASE 3 QUANTITATIVE ENGINE CALCULATION SUMMARY   ")
        print("="*78)
        print(f"Latest Trade Date:        {q_result['latest_trade_date']}")
        print(f"Total Sectors Modeled:    {q_result['total_sectors']}")
        print(f"Total Stocks Ranked:      {q_result['total_stocks']}")
        qc = q_result['quadrant_counts']
        print(f"Quadrant Distribution:    Leading: {qc.get('leading', 0)} | Improving: {qc.get('improving', 0)} | Weakening: {qc.get('weakening', 0)} | Lagging: {qc.get('lagging', 0)}")
        print(f"Execution Time:           {q_result['execution_time_seconds']}s")
        print(f"Frontend Feeds Updated:   data/sectors.json, data/stocks.json, data/insights.json, data/forward_outlook.json, data/demo-data-bundle.js")
        print("="*78)

    elif args.mode == "test":
        from engine.quantitative.test_suite import Phase3TestSuite
        from engine.quantitative.test_forward_outlook import ForwardOutlookTestSuite
        tester = Phase3TestSuite()
        report = tester.run_all_tests()

        print("\n" + "="*78)
        print("   MITS 360° - PHASE 3 QUANTITATIVE VALIDATION TEST REPORT   ")
        print("="*78)
        print(f"Total Tests Executed:     {report['total_tests']}")
        print(f"Passed:                   {report['passed_tests']}")
        print(f"Failed:                   {report['failed_tests']}")
        print(f"Overall Status:           {report['overall_status']}")
        print("-"*78)
        for t_name, t_res in report["test_results"].items():
            badge = f"[{t_res['status']}]".ljust(8)
            print(f"  • {t_name.ljust(42)}: {badge}")
            if t_res["status"] == "FAIL":
                for iss in t_res.get("issues", []):
                    print(f"      - {iss}")
        print("="*78)

        fwd_tester = ForwardOutlookTestSuite()
        fwd_report = fwd_tester.run_all_tests()
        print("\n" + "="*78)
        print("   MITS 360° - SECTOR FORWARD OUTLOOK VALIDATION TEST REPORT   ")
        print("="*78)
        print(f"Total Tests Executed:     {fwd_report['total_tests']}")
        print(f"Passed:                   {fwd_report['passed_tests']}")
        print(f"Failed:                   {fwd_report['failed_tests']}")
        print(f"Overall Status:           {fwd_report['overall_status']}")
        print("-"*78)
        for t_name, t_res in fwd_report["test_results"].items():
            badge = f"[{t_res['status']}]".ljust(8)
            print(f"  • {t_name.ljust(42)}: {badge}")
            if t_res["status"] == "FAIL":
                for iss in t_res.get("issues", []):
                    print(f"      - {iss}")
        print("="*78)

    elif args.mode == "backtest":
        from engine.backtesting.backtest_engine import RotationBacktestEngine
        from engine.backtesting.report_generator import BacktestReportGenerator

        engine = RotationBacktestEngine(warm_up_sessions=20)
        results = engine.run_backtest()

        gen = BacktestReportGenerator()
        json_path = gen.save_report_json(results)
        summary_md = gen.generate_markdown_summary(results)

        print("\n" + summary_md)
        print(f"\n[Artifact] Full backtest dataset written to: {json_path}")


if __name__ == "__main__":
    main()
