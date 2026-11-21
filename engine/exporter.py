"""
MITS 360° - Frontend Data Exporter
Generates clean, standardized, production-ready JSON and CSV datasets
in data/processed/ and data/metadata/ for future frontend consumption and analytical modeling.
"""

import json
import logging
from datetime import datetime
from typing import Dict, List, Any
import pandas as pd

from engine.config import (
    PROCESSED_STOCKS_DIR,
    PROCESSED_SECTORS_DIR,
    METADATA_DIR
)
from engine.db import get_connection

logger = logging.getLogger(__name__)


class FrontendExporter:
    """Exports structured data feeds from SQLite into processed JSON and CSV outputs."""

    def export_universe_json(self) -> Dict[str, Any]:
        """Exports the active stock universe with sector classifications."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT symbol, company_name, industry, series, isin, sector_id, sector_name, is_nifty500, is_verified, status
            FROM stocks_universe
            WHERE status = 'ACTIVE'
            ORDER BY symbol ASC;
        """)
        rows = cursor.fetchall()
        conn.close()

        stocks = []
        for r in rows:
            stocks.append({
                "symbol": r[0],
                "company_name": r[1],
                "industry": r[2],
                "series": r[3],
                "isin": r[4],
                "sector_id": r[5],
                "sector_name": r[6],
                "is_nifty500": bool(r[7]),
                "is_verified": bool(r[8]),
                "status": r[9]
            })

        output = {
            "metadata": {
                "system": "MITS 360° Data Engine",
                "feed_type": "STOCK_UNIVERSE",
                "total_active_stocks": len(stocks),
                "generated_at": datetime.utcnow().isoformat()
            },
            "stocks": stocks
        }

        out_path = PROCESSED_STOCKS_DIR / "universe.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2)

        return output

    def export_latest_eod_json(self) -> Dict[str, Any]:
        """Exports the latest available EOD price and volume data for all stocks."""
        conn = get_connection()
        cursor = conn.cursor()

        # Find latest trade date
        cursor.execute("SELECT MAX(trade_date) FROM daily_ohlcv;")
        latest_date = cursor.fetchone()[0]

        if not latest_date:
            conn.close()
            return {"error": "No EOD records found"}

        cursor.execute("""
            SELECT o.symbol, u.company_name, u.sector_id, u.sector_name,
                   o.trade_date, o.open, o.high, o.low, o.close, o.prev_close,
                   o.volume, o.turnover, o.num_trades, o.delivery_qty, o.delivery_pct,
                   ROUND(((o.close - o.prev_close) / o.prev_close) * 100, 2) AS change_pct
            FROM daily_ohlcv o
            LEFT JOIN stocks_universe u ON o.symbol = u.symbol
            WHERE o.trade_date = ?
            ORDER BY o.volume DESC;
        """, (latest_date,))
        rows = cursor.fetchall()
        conn.close()

        records = []
        for r in rows:
            records.append({
                "symbol": r[0],
                "company_name": r[1] or r[0],
                "sector_id": r[2] or "UNCLASSIFIED",
                "sector_name": r[3] or "Unclassified",
                "trade_date": r[4],
                "open": r[5],
                "high": r[6],
                "low": r[7],
                "close": r[8],
                "prev_close": r[9],
                "change_pct": r[15],
                "volume": r[10],
                "turnover": r[11],
                "num_trades": r[12],
                "delivery_qty": r[13],
                "delivery_pct": r[14]
            })

        output = {
            "metadata": {
                "system": "MITS 360° Data Engine",
                "feed_type": "LATEST_EOD_PRICES",
                "latest_trade_date": latest_date,
                "total_symbols": len(records),
                "generated_at": datetime.utcnow().isoformat()
            },
            "records": records
        }

        out_path = PROCESSED_STOCKS_DIR / "latest_eod.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2)

        return output

    def export_sector_mapping_json(self) -> Dict[str, Any]:
        """Exports the official sector catalog and constituent mappings."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT sector_id, sector_name, index_symbol, category, description, total_constituents
            FROM sector_definitions
            ORDER BY sector_id ASC;
        """)
        sector_rows = cursor.fetchall()

        sectors = []
        for s in sector_rows:
            sec_id = s[0]
            # Query true multi-index membership from stock_sector_map
            cursor.execute("""
                SELECT m.symbol, u.company_name, m.is_verified, m.mapping_source
                FROM stock_sector_map m
                JOIN stocks_universe u ON m.symbol = u.symbol
                WHERE m.sector_id = ? AND u.is_nifty500 = 1
                ORDER BY m.symbol ASC;
            """, (sec_id,))
            constituents = [
                {
                    "symbol": c[0],
                    "company_name": c[1],
                    "is_verified": bool(c[2]),
                    "source": c[3]
                }
                for c in cursor.fetchall()
            ]

            sectors.append({
                "sector_id": sec_id,
                "sector_name": s[1],
                "index_symbol": s[2],
                "category": s[3],
                "description": s[4],
                "total_constituents": len(constituents),
                "constituents": constituents
            })

        conn.close()

        output = {
            "metadata": {
                "system": "MITS 360° Data Engine",
                "feed_type": "SECTOR_CATALOG_AND_CONSTITUENTS",
                "total_sectors": len(sectors),
                "generated_at": datetime.utcnow().isoformat()
            },
            "sectors": sectors
        }

        out_path = PROCESSED_SECTORS_DIR / "sector_mapping.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2)

        return output

    def export_indices_json(self) -> Dict[str, Any]:
        """Exports latest and historical sectoral and benchmark indices data."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT MAX(trade_date) FROM daily_indices_ohlcv;")
        latest_date = cursor.fetchone()[0]

        latest_records = []
        if latest_date:
            cursor.execute("""
                SELECT index_symbol, index_name, trade_date, open, high, low, close,
                       points_change, change_pct, volume, turnover_cr, pe, pb, div_yield
                FROM daily_indices_ohlcv
                WHERE trade_date = ?
                ORDER BY index_symbol ASC;
            """, (latest_date,))
            for r in cursor.fetchall():
                latest_records.append({
                    "index_symbol": r[0],
                    "index_name": r[1],
                    "trade_date": r[2],
                    "open": r[3],
                    "high": r[4],
                    "low": r[5],
                    "close": r[6],
                    "points_change": r[7],
                    "change_pct": r[8],
                    "volume": r[9],
                    "turnover_cr": r[10],
                    "pe": r[11],
                    "pb": r[12],
                    "div_yield": r[13]
                })

        output = {
            "metadata": {
                "system": "MITS 360° Data Engine",
                "feed_type": "OFFICIAL_INDICES_EOD",
                "latest_trade_date": latest_date,
                "total_indices": len(latest_records),
                "benchmark_symbol": "NIFTY 500",
                "generated_at": datetime.utcnow().isoformat()
            },
            "indices": latest_records
        }

        out_path = PROCESSED_SECTORS_DIR / "latest_indices.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2)

        conn.close()
        return output

    def export_data_status_metadata(self) -> Dict[str, Any]:
        """Exports a consolidated system status metadata file."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT MAX(trade_date) FROM daily_ohlcv;")
        latest_date = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_ohlcv;")
        total_sessions = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_indices_ohlcv;")
        total_idx_sessions = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(DISTINCT index_symbol) FROM daily_indices_ohlcv;")
        total_indices = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM stocks_universe WHERE is_nifty500 = 1;")
        total_universe = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(*) FROM stocks_universe WHERE is_nifty500 = 1 AND is_verified = 1;")
        verified_sectors = cursor.fetchone()[0] or 0

        cursor.execute("SELECT MAX(download_timestamp) FROM bhavcopy_downloads WHERE status = 'SUCCESS';")
        last_download = cursor.fetchone()[0]

        conn.close()

        status_data = {
            "system": "MITS 360° Institutional Sector Rotation Intelligence",
            "phase": "PHASE 2 - NSE 500 DATA FOUNDATION ENGINE",
            "status": "OPERATIONAL",
            "latest_bhavcopy_date": latest_date,
            "total_trading_sessions_stored": total_sessions,
            "total_index_sessions_stored": total_idx_sessions,
            "total_indices_tracked": total_indices,
            "nifty500_universe_count": total_universe,
            "verified_sector_mappings_count": verified_sectors,
            "last_bhavcopy_download_time": last_download,
            "data_source": "Official NSE EOD Bhavcopy (UDiFF Format) & NSE Indices Publications",
            "disclaimer": "Official historical and EOD exchange data processed strictly for MITS 360° intelligence engine.",
            "last_pipeline_run": datetime.utcnow().isoformat()
        }

        out_path = METADATA_DIR / "data_status.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(status_data, f, indent=2)

        return status_data

    def run_all_exports(self) -> Dict[str, Any]:
        """Runs all export jobs."""
        logger.info("Exporting standardized JSON data feeds for frontend and analytics...")
        u = self.export_universe_json()
        e = self.export_latest_eod_json()
        s = self.export_sector_mapping_json()
        idx = self.export_indices_json()
        st = self.export_data_status_metadata()
        logger.info("All frontend data exports generated successfully.")
        return {
            "universe_exported": len(u.get("stocks", [])),
            "latest_eod_symbols": len(e.get("records", [])),
            "sectors_exported": len(s.get("sectors", [])),
            "indices_exported": len(idx.get("indices", [])),
            "status": st
        }
