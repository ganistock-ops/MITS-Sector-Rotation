"""
MITS 360° - SQLite Database Layer
Structured local storage for stocks universe, sector mappings, EOD Bhavcopy downloads, and historical OHLCV records.
"""

import sqlite3
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
from engine.config import DB_PATH

logger = logging.getLogger(__name__)

CURRENT_DB_PATH = DB_PATH


def use_ephemeral_db(ephemeral_path: Optional[Path] = None):
    """Switches active database connection target to ephemeral working database."""
    global CURRENT_DB_PATH
    if ephemeral_path is None:
        from engine.config import DATA_DIR
        CURRENT_DB_PATH = DATA_DIR / "cache" / "ephemeral_session.db"
    else:
        CURRENT_DB_PATH = ephemeral_path
    logger.info(f"Switched database connection target to ephemeral DB: {CURRENT_DB_PATH}")


def use_persistent_db():
    """Switches active database connection target back to persistent disk database."""
    global CURRENT_DB_PATH
    CURRENT_DB_PATH = DB_PATH
    logger.info(f"Switched database connection target to persistent DB: {CURRENT_DB_PATH}")


def get_connection() -> sqlite3.Connection:
    """Creates and returns an optimized SQLite connection with foreign keys enabled."""
    conn = sqlite3.connect(str(CURRENT_DB_PATH), timeout=30.0)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")  # Write-Ahead Logging for high concurrent read performance
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    """Initializes all database tables, constraints, and indexes."""
    conn = get_connection()
    cursor = conn.cursor()

    try:
        # 1. Stocks Universe Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stocks_universe (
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
            CREATE TABLE IF NOT EXISTS sector_definitions (
                sector_id TEXT PRIMARY KEY,
                sector_name TEXT NOT NULL,
                index_symbol TEXT,
                category TEXT,
                description TEXT,
                total_constituents INTEGER DEFAULT 0,
                last_updated TEXT
            );
        """)

        # 3. Stock to Sector Mapping Table (Supports primary and multi-sectoral taggings)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stock_sector_map (
                symbol TEXT NOT NULL,
                sector_id TEXT NOT NULL,
                mapping_source TEXT NOT NULL,
                is_verified INTEGER DEFAULT 1,
                notes TEXT,
                last_updated TEXT,
                PRIMARY KEY (symbol, sector_id),
                FOREIGN KEY (symbol) REFERENCES stocks_universe(symbol) ON DELETE CASCADE
            );
        """)

        # 4. Daily OHLCV Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_ohlcv (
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

        # 5. Bhavcopy Downloads Audit Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bhavcopy_downloads (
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

        # 6. Daily Indices OHLCV Table (Official Sectoral Indices & Benchmark Nifty 500)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_indices_ohlcv (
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

        # 7. Data Quality & Audit Logs Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS data_quality_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                trade_date TEXT,
                check_type TEXT NOT NULL,
                status TEXT NOT NULL,
                anomalies_count INTEGER DEFAULT 0,
                details TEXT
            );
        """)

        # Performance Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ohlcv_date ON daily_ohlcv(trade_date);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ohlcv_symbol_date ON daily_ohlcv(symbol, trade_date);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_universe_sector ON stocks_universe(sector_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_mapping_sector ON stock_sector_map(sector_id);")

        conn.commit()
        logger.info("MITS 360° SQLite database tables and indexes initialized successfully.")
    except Exception as e:
        conn.rollback()
        logger.error(f"Database initialization error: {e}")
        raise
    finally:
        conn.close()


def upsert_stocks(stocks_list: List[Dict[str, Any]]):
    """Upserts stocks into stocks_universe table."""
    conn = get_connection()
    cursor = conn.cursor()
    now_str = datetime.utcnow().isoformat()

    cursor.executemany("""
        INSERT INTO stocks_universe (
            symbol, company_name, industry, series, isin, sector_id, sector_name,
            is_nifty500, is_verified, status, date_added, last_updated
        ) VALUES (
            :symbol, :company_name, :industry, :series, :isin, :sector_id, :sector_name,
            :is_nifty500, :is_verified, :status, :date_added, :last_updated
        )
        ON CONFLICT(symbol) DO UPDATE SET
            company_name = excluded.company_name,
            industry = excluded.industry,
            series = excluded.series,
            isin = excluded.isin,
            sector_id = COALESCE(excluded.sector_id, stocks_universe.sector_id),
            sector_name = COALESCE(excluded.sector_name, stocks_universe.sector_name),
            is_nifty500 = excluded.is_nifty500,
            is_verified = excluded.is_verified,
            status = 'ACTIVE',
            last_updated = excluded.last_updated;
    """, stocks_list)

    conn.commit()
    conn.close()


def upsert_daily_ohlcv(records: List[Dict[str, Any]]) -> int:
    """Inserts or updates daily OHLCV records."""
    if not records:
        return 0

    conn = get_connection()
    cursor = conn.cursor()

    cursor.executemany("""
        INSERT INTO daily_ohlcv (
            symbol, trade_date, series, open, high, low, close, prev_close,
            volume, turnover, num_trades, delivery_qty, delivery_pct, data_format, created_at
        ) VALUES (
            :symbol, :trade_date, :series, :open, :high, :low, :close, :prev_close,
            :volume, :turnover, :num_trades, :delivery_qty, :delivery_pct, :data_format, :created_at
        )
        ON CONFLICT(symbol, trade_date) DO UPDATE SET
            open = excluded.open,
            high = excluded.high,
            low = excluded.low,
            close = excluded.close,
            prev_close = excluded.prev_close,
            volume = excluded.volume,
            turnover = excluded.turnover,
            num_trades = excluded.num_trades,
            delivery_qty = COALESCE(excluded.delivery_qty, daily_ohlcv.delivery_qty),
            delivery_pct = COALESCE(excluded.delivery_pct, daily_ohlcv.delivery_pct),
            data_format = excluded.data_format;
    """, records)

    count = cursor.rowcount
    conn.commit()
    conn.close()
    return count


def upsert_daily_indices_ohlcv(records: List[Dict[str, Any]]) -> int:
    """Inserts or updates official daily index OHLCV records."""
    if not records:
        return 0

    conn = get_connection()
    cursor = conn.cursor()

    cursor.executemany("""
        INSERT INTO daily_indices_ohlcv (
            index_symbol, index_name, trade_date, open, high, low, close,
            points_change, change_pct, volume, turnover_cr, pe, pb, div_yield, created_at
        ) VALUES (
            :index_symbol, :index_name, :trade_date, :open, :high, :low, :close,
            :points_change, :change_pct, :volume, :turnover_cr, :pe, :pb, :div_yield, :created_at
        )
        ON CONFLICT(index_symbol, trade_date) DO UPDATE SET
            open = excluded.open,
            high = excluded.high,
            low = excluded.low,
            close = excluded.close,
            points_change = excluded.points_change,
            change_pct = excluded.change_pct,
            volume = excluded.volume,
            turnover_cr = excluded.turnover_cr,
            pe = excluded.pe,
            pb = excluded.pb,
            div_yield = excluded.div_yield;
    """, records)

    count = cursor.rowcount
    conn.commit()
    conn.close()
    return count


def record_bhavcopy_download(trade_date: str, file_name: str, file_format: str,
                             record_count: int, eq_record_count: int, file_size: int,
                             status: str, checksum: str = ""):
    """Records audit details of a downloaded Bhavcopy file."""
    conn = get_connection()
    cursor = conn.cursor()
    now_str = datetime.utcnow().isoformat()

    cursor.execute("""
        INSERT INTO bhavcopy_downloads (
            trade_date, file_name, file_format, record_count, eq_record_count,
            file_size_bytes, download_timestamp, status, checksum
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(trade_date) DO UPDATE SET
            file_name = excluded.file_name,
            file_format = excluded.file_format,
            record_count = excluded.record_count,
            eq_record_count = excluded.eq_record_count,
            file_size_bytes = excluded.file_size_bytes,
            download_timestamp = excluded.download_timestamp,
            status = excluded.status,
            checksum = excluded.checksum;
    """, (trade_date, file_name, file_format, record_count, eq_record_count, file_size, now_str, status, checksum))

    conn.commit()
    conn.close()


def log_data_quality(trade_date: Optional[str], check_type: str, status: str,
                     anomalies_count: int = 0, details: str = ""):
    """Logs a data validation check result."""
    conn = get_connection()
    cursor = conn.cursor()
    now_str = datetime.utcnow().isoformat()

    cursor.execute("""
        INSERT INTO data_quality_logs (timestamp, trade_date, check_type, status, anomalies_count, details)
        VALUES (?, ?, ?, ?, ?, ?);
    """, (now_str, trade_date, check_type, status, anomalies_count, details))

    conn.commit()
    conn.close()
