"""
MITS 360° - Ephemeral Database Store
Initializes, loads, and indexes temporary in-memory / cache SQLite database
from Parquet files and static metadata definitions.
Enables 100% of the existing quantitative calculation models, breadth engines,
leadership ranking, signal filters, backtesting, and validation test suite
to execute with zero modification to mathematical logic.
"""

import os
import json
import time
import sqlite3
import logging
from pathlib import Path
from typing import Dict, Any, Optional
import pandas as pd

from engine.config import DATA_DIR, UNIVERSE_DIR, SECTOR_MAP_DIR
from engine.db import use_ephemeral_db, use_persistent_db

logger = logging.getLogger(__name__)

CACHE_DIR = DATA_DIR / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
EPHEMERAL_DB_PATH = CACHE_DIR / "ephemeral_session.db"


class EphemeralStore:
    """Constructs and manages an ephemeral SQLite database session from Parquet and metadata files."""

    def __init__(self, db_path: Path = EPHEMERAL_DB_PATH):
        self.db_path = db_path

    def build_store(
        self,
        stocks_parquet_path: Optional[Path] = None,
        indices_parquet_path: Optional[Path] = None
    ) -> Dict[str, Any]:
        """
        Builds and populates the ephemeral SQLite database session:
        1. stocks_universe from nifty500_universe_latest.csv
        2. sector_definitions from sector_definitions.json
        3. stock_sector_map from stock_sector_mapping.csv
        4. daily_indices_ohlcv from indices_ohlcv.parquet
        5. daily_ohlcv from stocks_ohlcv.parquet
        Creates all requisite indexes for sub-millisecond query performance.
        """
        logger.info(f"Building ephemeral database session at {self.db_path}...")
        t0 = time.time()

        if stocks_parquet_path is None:
            stocks_parquet_path = CACHE_DIR / "stocks_ohlcv.parquet"
        if indices_parquet_path is None:
            indices_parquet_path = CACHE_DIR / "indices_ohlcv.parquet"

        if not stocks_parquet_path.exists():
            raise FileNotFoundError(f"Missing stocks Parquet cache: {stocks_parquet_path}")
        if not indices_parquet_path.exists():
            raise FileNotFoundError(f"Missing indices Parquet cache: {indices_parquet_path}")

        # Remove existing ephemeral database if present to ensure clean state
        if self.db_path.exists():
            try:
                self.db_path.unlink()
            except Exception as e:
                logger.warning(f"Could not remove old ephemeral db: {e}")

        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = OFF;")  # Fast in-memory writing
        conn.execute("PRAGMA cache_size = -64000;")  # 64MB cache

        cursor = conn.cursor()

        # 1. Stocks Universe Table
        cursor.execute("""
            CREATE TABLE stocks_universe (
                symbol TEXT PRIMARY KEY,
                company_name TEXT NOT NULL,
                industry TEXT,
                series TEXT DEFAULT 'EQ',
                isin TEXT,
                sector_id TEXT,
                sector_name TEXT,
                is_nifty500 INTEGER DEFAULT 1,
                is_verified INTEGER DEFAULT 1,
                status TEXT DEFAULT 'ACTIVE',
                date_added TEXT,
                date_removed TEXT,
                last_updated TEXT
            );
        """)

        # 2. Sector Definitions Table
        cursor.execute("""
            CREATE TABLE sector_definitions (
                sector_id TEXT PRIMARY KEY,
                sector_name TEXT NOT NULL,
                index_symbol TEXT,
                category TEXT,
                description TEXT,
                total_constituents INTEGER DEFAULT 0,
                last_updated TEXT
            );
        """)

        # 3. Stock to Sector Mapping Table
        cursor.execute("""
            CREATE TABLE stock_sector_map (
                symbol TEXT NOT NULL,
                sector_id TEXT NOT NULL,
                mapping_source TEXT NOT NULL,
                is_verified INTEGER DEFAULT 1,
                notes TEXT,
                last_updated TEXT,
                PRIMARY KEY (symbol, sector_id)
            );
        """)

        # 4. Daily OHLCV Table
        cursor.execute("""
            CREATE TABLE daily_ohlcv (
                symbol TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                series TEXT DEFAULT 'EQ',
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                prev_close REAL,
                volume INTEGER NOT NULL,
                turnover REAL,
                num_trades INTEGER,
                delivery_qty INTEGER,
                delivery_pct REAL,
                data_format TEXT DEFAULT 'UDIFF',
                created_at TEXT,
                PRIMARY KEY (symbol, trade_date)
            );
        """)

        # 5. Daily Indices OHLCV Table
        cursor.execute("""
            CREATE TABLE daily_indices_ohlcv (
                index_symbol TEXT NOT NULL,
                index_name TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL NOT NULL,
                points_change REAL,
                change_pct REAL,
                volume INTEGER,
                turnover_cr REAL,
                pe REAL,
                pb REAL,
                div_yield REAL,
                created_at TEXT,
                PRIMARY KEY (index_symbol, trade_date)
            );
        """)

        # 6. Bhavcopy Downloads Audit Table
        cursor.execute("""
            CREATE TABLE bhavcopy_downloads (
                trade_date TEXT PRIMARY KEY,
                file_name TEXT NOT NULL,
                file_format TEXT NOT NULL,
                record_count INTEGER NOT NULL,
                eq_record_count INTEGER NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                download_timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                checksum TEXT
            );
        """)
        conn.commit()

        # Load Metadata: Universe
        u_csv = UNIVERSE_DIR / "nifty500_universe_latest.csv"
        if u_csv.exists():
            df_u = pd.read_csv(u_csv)
            for col in ["series", "isin", "sector_id", "sector_name", "date_added", "date_removed", "last_updated"]:
                if col not in df_u.columns:
                    df_u[col] = None
            if "status" not in df_u.columns:
                df_u["status"] = "ACTIVE"
            if "is_nifty500" not in df_u.columns:
                df_u["is_nifty500"] = 1
            if "is_verified" not in df_u.columns:
                df_u["is_verified"] = 1

            df_u[["symbol", "company_name", "industry", "series", "isin", "sector_id", "sector_name",
                  "is_nifty500", "is_verified", "status", "date_added", "date_removed", "last_updated"]].to_sql(
                "stocks_universe", conn, if_exists="append", index=False
            )
            count_universe = len(df_u)
        else:
            count_universe = 0

        # Load Metadata: Sector Definitions & Stock Sector Map
        s_json = SECTOR_MAP_DIR / "sector_definitions.json"
        if s_json.exists():
            with open(s_json, "r", encoding="utf-8") as f:
                s_data = json.load(f)
            s_rows = []
            map_rows = []
            for item in s_data.get("sectors", []):
                sec_id = item["sector_id"]
                s_rows.append({
                    "sector_id": sec_id,
                    "sector_name": item["sector_name"],
                    "index_symbol": item.get("index_symbol"),
                    "category": item.get("category"),
                    "description": item.get("description"),
                    "total_constituents": item.get("constituents_count", 0),
                    "last_updated": item.get("last_updated")
                })
                for sym in item.get("constituents", []):
                    map_rows.append({
                        "symbol": sym,
                        "sector_id": sec_id,
                        "mapping_source": "OFFICIAL_NSE",
                        "is_verified": 1,
                        "notes": "Official Sector Constituent",
                        "last_updated": item.get("last_updated")
                    })

            pd.DataFrame(s_rows).to_sql("sector_definitions", conn, if_exists="append", index=False)
            pd.DataFrame(map_rows).to_sql("stock_sector_map", conn, if_exists="append", index=False)
            count_sectors = len(s_rows)
            count_mapping = len(map_rows)
        else:
            count_sectors = 0
            count_mapping = 0

        # Load Parquet Data: Daily Indices OHLCV
        df_idx = pd.read_parquet(indices_parquet_path)
        for col in ["open", "high", "low", "points_change", "change_pct", "volume", "turnover_cr", "pe", "pb", "div_yield", "created_at"]:
            if col not in df_idx.columns:
                df_idx[col] = None
        df_idx[["index_symbol", "index_name", "trade_date", "open", "high", "low", "close",
                "points_change", "change_pct", "volume", "turnover_cr", "pe", "pb", "div_yield", "created_at"]].to_sql(
            "daily_indices_ohlcv", conn, if_exists="append", index=False
        )
        count_indices_rows = len(df_idx)

        # Load Parquet Data: Daily Stocks OHLCV
        df_stk = pd.read_parquet(stocks_parquet_path)
        for col in ["series", "turnover", "num_trades", "delivery_qty", "delivery_pct", "data_format", "created_at"]:
            if col not in df_stk.columns:
                df_stk[col] = None
        df_stk[["symbol", "trade_date", "series", "open", "high", "low", "close", "prev_close",
                "volume", "turnover", "num_trades", "delivery_qty", "delivery_pct", "data_format", "created_at"]].to_sql(
            "daily_ohlcv", conn, if_exists="append", index=False
        )
        count_stocks_rows = len(df_stk)

        # Create Indexes for instantaneous quantitative filtering
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stk_sym_dt ON daily_ohlcv(symbol, trade_date);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stk_dt ON daily_ohlcv(trade_date);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_idx_sym_dt ON daily_indices_ohlcv(index_symbol, trade_date);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_idx_dt ON daily_indices_ohlcv(trade_date);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_map_sec_sym ON stock_sector_map(sector_id, symbol);")
        conn.commit()
        conn.close()

        # Switch global db connection to ephemeral database
        use_ephemeral_db(self.db_path)

        elapsed = time.time() - t0
        db_size_bytes = self.db_path.stat().st_size
        logger.info(
            f"Ephemeral database populated in {elapsed:.2f}s ({db_size_bytes/1024/1024:.2f} MB): "
            f"universe={count_universe}, sectors={count_sectors}, mappings={count_mapping}, "
            f"indices_rows={count_indices_rows}, stocks_rows={count_stocks_rows}."
        )

        return {
            "duration_seconds": round(elapsed, 2),
            "ephemeral_db_size_bytes": db_size_bytes,
            "ephemeral_db_path": str(self.db_path),
            "counts": {
                "stocks_universe": count_universe,
                "sector_definitions": count_sectors,
                "stock_sector_map": count_mapping,
                "daily_indices_ohlcv": count_indices_rows,
                "daily_ohlcv": count_stocks_rows
            }
        }
